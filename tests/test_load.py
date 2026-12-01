"""Load: all-or-nothing writes to core. Needs the test database (migrated and seeded)."""

import datetime as dt
import hashlib
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from pipeline.acquire import RawFileModifiedError
from pipeline.load import LoadError, load_report, mark_failed
from pipeline.validate import WARN, Finding

MAY_25, APR, MAY = dt.date(2025, 5, 1), dt.date(2026, 4, 1), dt.date(2026, 5, 1)
ZONES = ["North Central", "North East", "North West", "South East", "South South", "South West"]

N_STATES = 2 * 3  # two states x three months
N_AGGREGATES = 3 + 6  # three national months + six zones
N_ROWS = N_STATES + N_AGGREGATES


@pytest.fixture(autouse=True)
def empty_tables(engine):
    """Every test starts with no facts and an empty log. Dimensions and seeds are kept."""
    assert engine.url.database.endswith("_test"), "refusing to truncate a non-test database"
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE core.fact_fuel_price_state, core.fact_fuel_price_aggregate, "
                "raw.validation_issue, raw.ingestion_log RESTART IDENTITY"
            )
        )


def count(engine, table: str) -> int:
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()


def log_row(engine, file_id: int):
    sql = text("SELECT * FROM raw.ingestion_log WHERE file_id = :file_id")
    with engine.connect() as conn:
        return conn.execute(sql, {"file_id": file_id}).mappings().one()


def register(engine, tmp_path, content: bytes = b"pretend this is an xlsx"):
    """What acquire does: put a file on disk and log it as 'running'."""
    path = tmp_path / "PMS_MAY_2026.xlsx"
    path.write_bytes(content)
    sha = hashlib.sha256(content).hexdigest()
    sql = text(
        """
        INSERT INTO raw.ingestion_log (file_name, sha256, report_vintage, status, landing_path)
        VALUES (:name, :sha, :vintage, 'running', :landing)
        RETURNING file_id
        """
    )
    params = {"name": path.name, "sha": sha, "vintage": MAY, "landing": f"pms/2026-05/{path.name}"}
    with engine.begin() as conn:
        file_id = conn.execute(sql, params).scalar_one()
    return SimpleNamespace(file_id=file_id, path=path, sha256=sha)


def make_states(file_id: int) -> pd.DataFrame:
    rows = [
        {
            "product_code": "PMS",
            "state_code": code,
            "price_month": month,
            "report_vintage": MAY,
            "avg_price_ngn": 1000.0 + i + 100 * m,
            "source_file_id": file_id,
        }
        for m, month in enumerate([MAY_25, APR, MAY])
        for i, code in enumerate(["NG-LA", "NG-FC"])
    ]
    return pd.DataFrame(rows)


def make_aggregates(file_id: int) -> pd.DataFrame:
    base = {"product_code": "PMS", "report_vintage": MAY, "source_file_id": file_id}
    national = [
        {**base, "level": "national", "area": "Nigeria", "price_month": month, "avg_price_ngn": p}
        for month, p in zip([MAY_25, APR, MAY], [1027.76, 1532.93, 1596.25], strict=True)
    ]
    zones = [
        {**base, "level": "zone", "area": zone, "price_month": MAY, "avg_price_ngn": 1500.0 + i}
        for i, zone in enumerate(ZONES)
    ]
    return pd.DataFrame(national + zones)


def load(engine, f, *, aggregates=None, findings=()):
    return load_report(
        engine,
        file_id=f.file_id,
        path=f.path,
        sha256=f.sha256,
        states=make_states(f.file_id),
        aggregates=make_aggregates(f.file_id) if aggregates is None else aggregates,
        findings=list(findings),
    )


def test_load_writes_every_row_and_marks_success(engine, tmp_path):
    f = register(engine, tmp_path)

    rows = load(engine, f)

    assert rows == N_ROWS
    assert count(engine, "core.fact_fuel_price_state") == N_STATES
    assert count(engine, "core.fact_fuel_price_aggregate") == N_AGGREGATES
    row = log_row(engine, f.file_id)
    assert row["status"] == "success"
    assert row["rows_loaded"] == N_ROWS
    assert row["finished_at"] is not None
    assert row["error_message"] is None


def test_loading_twice_changes_nothing(engine, tmp_path):
    f = register(engine, tmp_path)
    warn = Finding("zone_mean", WARN, "North Central differs")

    load(engine, f, findings=[warn])
    load(engine, f, findings=[warn])

    assert count(engine, "core.fact_fuel_price_state") == N_STATES
    assert count(engine, "core.fact_fuel_price_aggregate") == N_AGGREGATES
    assert count(engine, "raw.validation_issue") == 1  # replaced, not doubled
    assert log_row(engine, f.file_id)["status"] == "success"


def test_every_fact_row_points_at_the_files_log_row(engine, tmp_path):
    f = register(engine, tmp_path)

    load(engine, f)

    for table in ("core.fact_fuel_price_state", "core.fact_fuel_price_aggregate"):
        with engine.connect() as conn:
            other = conn.execute(
                text(f"SELECT count(*) FROM {table} WHERE source_file_id <> :id"),
                {"id": f.file_id},
            ).scalar_one()
        assert other == 0


def test_warnings_are_stored_against_the_file(engine, tmp_path):
    f = register(engine, tmp_path)

    load(engine, f, findings=[Finding("zone_mean", WARN, "North Central differs")])

    with engine.connect() as conn:
        issue = conn.execute(text("SELECT * FROM raw.validation_issue")).mappings().one()
    assert issue["file_id"] == f.file_id
    assert (issue["rule"], issue["severity"]) == ("zone_mean", "WARN")


def test_a_failure_halfway_leaves_no_fact_rows_and_a_failed_log_row(engine, tmp_path):
    f = register(engine, tmp_path)
    bad = make_aggregates(f.file_id)
    bad.loc[bad.index[-1], "area"] = "Middle Belt"  # breaks the CHECK, after the states went in

    with pytest.raises(IntegrityError):
        load(engine, f, aggregates=bad)

    # The states were inserted first, so zero state rows proves one transaction covers both.
    assert count(engine, "core.fact_fuel_price_state") == 0
    assert count(engine, "core.fact_fuel_price_aggregate") == 0
    row = log_row(engine, f.file_id)
    assert row["status"] == "failed"  # written in a second transaction, so it survived
    assert row["error_message"].startswith("IntegrityError")


def test_a_file_that_changed_since_registration_is_refused(engine, tmp_path):
    f = register(engine, tmp_path)
    f.path.write_bytes(b"someone edited this file")

    with pytest.raises(RawFileModifiedError):
        load(engine, f)

    assert count(engine, "core.fact_fuel_price_state") == 0
    assert log_row(engine, f.file_id)["status"] == "running"  # restore the file; not 'failed'


def test_a_file_that_is_not_running_cannot_be_loaded(engine, tmp_path):
    f = register(engine, tmp_path)
    mark_failed(engine, f.file_id, "layout changed")

    with pytest.raises(LoadError):
        load(engine, f)

    assert count(engine, "core.fact_fuel_price_state") == 0
    assert log_row(engine, f.file_id)["status"] == "failed"


def test_mark_failed_never_turns_a_loaded_file_into_a_failed_one(engine, tmp_path):
    f = register(engine, tmp_path)
    load(engine, f)

    mark_failed(engine, f.file_id, "too late")

    assert log_row(engine, f.file_id)["status"] == "success"
