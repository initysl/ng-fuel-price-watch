"""Marts: the views, on a few hand-inserted rows. Needs the test database (migrated, seeded)."""

import datetime as dt
import hashlib

import pytest
from sqlalchemy import text

from pipeline.db import apply_marts

MAY_25, MAR, APR, MAY = (
    dt.date(2025, 5, 1),
    dt.date(2026, 3, 1),
    dt.date(2026, 4, 1),
    dt.date(2026, 5, 1),
)


@pytest.fixture(autouse=True)
def fresh(engine):
    """Create the views, and start every test with no facts and an empty log."""
    assert engine.url.database.endswith("_test"), "refusing to truncate a non-test database"
    apply_marts(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE core.fact_fuel_price_state, core.fact_fuel_price_aggregate, "
                "raw.validation_issue, raw.ingestion_log RESTART IDENTITY"
            )
        )


def new_file(engine, name: str, vintage: dt.date) -> int:
    """A log row standing in for a loaded file, so facts have a source_file_id."""
    sql = text(
        """
        INSERT INTO raw.ingestion_log (file_name, sha256, report_vintage, status, landing_path)
        VALUES (:name, :sha, :vintage, 'success', :name)
        RETURNING file_id
        """
    )
    sha = hashlib.sha256(name.encode()).hexdigest()
    with engine.begin() as conn:
        return conn.execute(sql, {"name": name, "sha": sha, "vintage": vintage}).scalar_one()


def add_prices(engine, file_id: int, vintage: dt.date, month: dt.date, prices: dict[str, float]):
    sql = text(
        """
        INSERT INTO core.fact_fuel_price_state
            (product_code, state_code, price_month, report_vintage, avg_price_ngn, source_file_id)
        VALUES ('PMS', :code, :month, :vintage, :price, :file_id)
        """
    )
    records = [
        {"code": code, "month": month, "vintage": vintage, "price": price, "file_id": file_id}
        for code, price in prices.items()
    ]
    with engine.begin() as conn:
        conn.execute(sql, records)


def rows(engine, sql: str, **params) -> list[dict]:
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text(sql), params).mappings()]


def one_state(engine, code: str, month: dt.date) -> dict:
    sql = "SELECT * FROM mart.state_monthly WHERE state_code = :code AND price_month = :month"
    [row] = rows(engine, sql, code=code, month=month)
    return row


# fuel_price_latest and revisions


def two_editions(engine):
    """March 2026 first published at 1000, then restated to 1010 in the May edition."""
    old = new_file(engine, "old.xlsx", APR)
    new = new_file(engine, "new.xlsx", MAY)
    add_prices(engine, old, APR, MAR, {"NG-LA": 1000.0})
    add_prices(engine, new, MAY, MAR, {"NG-LA": 1010.0})


def test_latest_picks_the_newer_edition(engine):
    two_editions(engine)

    [row] = rows(engine, "SELECT * FROM mart.fuel_price_latest")

    assert float(row["avg_price_ngn"]) == 1010.0
    assert row["report_vintage"] == MAY


def test_revisions_shows_exactly_the_changed_value(engine):
    two_editions(engine)

    [row] = rows(engine, "SELECT * FROM mart.revisions")

    assert (row["state_code"], row["price_month"]) == ("NG-LA", MAR)
    assert (row["previous_vintage"], row["new_vintage"]) == (APR, MAY)
    assert float(row["change_ngn"]) == 10.0
    assert float(row["change_pct"]) == pytest.approx(1.0)


def test_revisions_is_empty_when_editions_agree(engine):
    old = new_file(engine, "old.xlsx", APR)
    new = new_file(engine, "new.xlsx", MAY)
    add_prices(engine, old, APR, MAR, {"NG-LA": 1000.0})
    add_prices(engine, new, MAY, MAR, {"NG-LA": 1000.0})

    assert rows(engine, "SELECT * FROM mart.revisions") == []


# state_monthly


def test_month_on_month_and_year_on_year(engine):
    f = new_file(engine, "may.xlsx", MAY)
    add_prices(engine, f, MAY, MAY_25, {"NG-LA": 800.0})
    add_prices(engine, f, MAY, APR, {"NG-LA": 1000.0})
    add_prices(engine, f, MAY, MAY, {"NG-LA": 1100.0})

    row = one_state(engine, "NG-LA", MAY)

    assert float(row["mom_pct"]) == pytest.approx(10.0)  # 1000 -> 1100
    assert float(row["yoy_pct"]) == pytest.approx(37.5)  # 800 -> 1100


def test_a_missing_month_gives_null_not_a_wrong_comparison(engine):
    # No April row. LAG(..., 12) would silently compare against the wrong month.
    f = new_file(engine, "may.xlsx", MAY)
    add_prices(engine, f, MAY, MAY_25, {"NG-LA": 800.0})
    add_prices(engine, f, MAY, MAY, {"NG-LA": 1100.0})

    row = one_state(engine, "NG-LA", MAY)

    assert row["mom_pct"] is None
    assert float(row["yoy_pct"]) == pytest.approx(37.5)


def test_ranks_and_gap_to_the_national_mean(engine):
    f = new_file(engine, "may.xlsx", MAY)
    add_prices(engine, f, MAY, MAY, {"NG-LA": 1000.0, "NG-FC": 1100.0, "NG-KN": 1200.0})

    kano = one_state(engine, "NG-KN", MAY)
    lagos = one_state(engine, "NG-LA", MAY)

    assert (kano["rank_expensive"], kano["rank_cheapest"]) == (1, 3)
    assert (lagos["rank_expensive"], lagos["rank_cheapest"]) == (3, 1)
    assert float(kano["national_avg_ngn"]) == pytest.approx(1100.0)
    assert float(kano["vs_national_ngn"]) == pytest.approx(100.0)
    assert kano["zone"] == "North West"


# zone_monthly


def test_zone_averages_are_computed_from_the_states(engine):
    f = new_file(engine, "may.xlsx", MAY)
    # Lagos and Ogun are both South West; Kano is North West.
    add_prices(engine, f, MAY, MAY, {"NG-LA": 1000.0, "NG-OG": 1100.0, "NG-KN": 1200.0})

    by_zone = {r["zone"]: r for r in rows(engine, "SELECT * FROM mart.zone_monthly")}

    assert float(by_zone["South West"]["avg_price_ngn"]) == pytest.approx(1050.0)
    assert by_zone["South West"]["n_states"] == 2
    assert float(by_zone["North West"]["avg_price_ngn"]) == pytest.approx(1200.0)
    assert by_zone["South West"]["mom_pct"] is None  # no April rows


# price_spread


def test_price_spread(engine):
    f = new_file(engine, "may.xlsx", MAY)
    add_prices(engine, f, MAY, MAY, {"NG-LA": 1000.0, "NG-OG": 1000.0, "NG-KN": 1300.0})

    [row] = rows(engine, "SELECT * FROM mart.price_spread")

    assert float(row["max_price_ngn"]) == 1300.0
    assert float(row["min_price_ngn"]) == 1000.0
    assert float(row["spread_ngn"]) == 300.0
    assert float(row["max_min_ratio"]) == pytest.approx(1.3)
    assert row["most_expensive_state"] == "NG-KN"
    assert row["cheapest_state"] == "NG-LA"  # a tie, broken by state_code


# persistence_12m

TEN_STATES = [
    "NG-AB", "NG-AD", "NG-AK", "NG-AN", "NG-BA",
    "NG-BY", "NG-BE", "NG-BO", "NG-CR", "NG-DE",
]  # fmt: skip


def months_ending(last: dt.date, n: int) -> list[dt.date]:
    months, year, month = [], last.year, last.month
    for _ in range(n):
        months.append(dt.date(year, month, 1))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return months[::-1]


def test_persistence_counts_the_latest_12_months_only(engine):
    f = new_file(engine, "may.xlsx", MAY)
    for month in months_ending(MAY, 14):  # two months older than the window
        prices = {code: 1000.0 + 10 * i for i, code in enumerate(TEN_STATES)}
        add_prices(engine, f, MAY, month, prices)

    result = {r["state_code"]: r for r in rows(engine, "SELECT * FROM mart.persistence_12m")}

    for i, code in enumerate(TEN_STATES):
        assert result[code]["months_in_window"] == 12  # not 14
        if i >= 5:  # the five dearest, every month
            assert (result[code]["months_top5"], result[code]["months_bottom5"]) == (12, 0)
        else:  # the five cheapest, every month
            assert (result[code]["months_top5"], result[code]["months_bottom5"]) == (0, 12)
