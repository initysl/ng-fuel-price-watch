"""Transform: each stage on tiny hand-made tables (no xlsx, no database)."""

import datetime as dt
from types import SimpleNamespace

import pandas as pd
import pytest

from pipeline.transform import (
    AGGREGATE_COLUMNS,
    STATE_COLUMNS,
    ZONE_NAMES,
    BadPriceError,
    DuplicateKeyError,
    TransformedReport,
    UnknownStateError,
    UnknownZoneError,
    add_metadata,
    build_aggregates,
    check_unique_states,
    clean_prices,
    map_states,
    national_rows,
    normalise_state_name,
    to_long,
    transform_report,
    zone_rows,
)

MAY_25, APR, MAY = dt.date(2025, 5, 1), dt.date(2026, 4, 1), dt.date(2026, 5, 1)


def wide_table(*rows: list) -> pd.DataFrame:
    """Same shape as RawReport.states / .national: label_raw + one column per month."""
    return pd.DataFrame(list(rows), columns=["label_raw", MAY_25, APR, MAY])


# Name normalisation


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Akwa-Ibom State ", "akwa ibom"),  # hyphen, the word "state", stray spaces
        ("CROSS RIVER", "cross river"),  # case
        ("FCT, Abuja", "fct abuja"),  # comma
        ("Lagos State", "lagos"),
        (" LAGOS ", "lagos"),
        ("Akwa\u00a0Ibom", "akwa ibom"),  # non-breaking space from Excel
        ("Nassarawa", "nassarawa"),  # spelling is NOT fixed here: the alias table does that
        ("Crossriver", "crossriver"),  # a missing space is not restored either
    ],
)
def test_normalise_state_name(raw, expected):
    assert normalise_state_name(raw) == expected


# Stage 1: wide -> long


def test_to_long_gives_one_row_per_label_and_month():
    wide = wide_table(["Lagos", 1077.05, 1486.17, 1561.22], ["Abuja", 1029.8, 1553.75, 1602.64])

    long = to_long(wide)

    assert list(long.columns) == ["label_raw", "price_month", "price_raw"]
    assert len(long) == 2 * 3  # labels x months
    lagos = long[long["label_raw"] == "Lagos"].set_index("price_month")["price_raw"]
    assert lagos.to_dict() == {MAY_25: 1077.05, APR: 1486.17, MAY: 1561.22}


def test_to_long_works_on_the_national_row_too():
    long = to_long(wide_table(["AVERAGE", 1027.76, 1532.93, 1596.25]))

    assert len(long) == 3
    assert long["price_month"].tolist() == [MAY_25, APR, MAY]


def test_to_long_keeps_raw_values_untouched():
    long = to_long(wide_table(["Nassarawa ", "1,561.22", None, 1561.2165960582454]))

    assert long["label_raw"].unique().tolist() == ["Nassarawa "]  # spelling and spaces kept
    assert long["price_raw"].tolist()[0] == "1,561.22"  # text stays text: stage 2 cleans it
    assert long["price_raw"].tolist()[2] == 1561.2165960582454  # full precision


# Stage 2: clean numbers


def test_clean_prices_turns_text_into_numbers():
    long = to_long(wide_table(["Lagos", "₦1,561.22 ", " 1486.17", 1077]))

    clean = clean_prices(long)

    assert list(clean.columns) == ["label_raw", "price_month", "avg_price_ngn"]
    assert clean["avg_price_ngn"].tolist() == [1561.22, 1486.17, 1077.0]
    assert clean["avg_price_ngn"].dtype == "float64"


def test_clean_prices_keeps_full_precision():
    clean = clean_prices(to_long(wide_table(["Lagos", 1561.2165960582454, 1.0, 2.0])))

    assert clean["avg_price_ngn"].tolist()[0] == 1561.2165960582454  # exact, not rounded


def test_clean_prices_reports_every_bad_cell():
    long = to_long(wide_table(["Lagos", "n/a", 1486.17, 1561.22], ["Kano", 1.0, 2.0, True]))

    with pytest.raises(BadPriceError) as err:
        clean_prices(long)

    message = str(err.value)
    assert "2 price cell(s)" in message
    assert "'Lagos' May-2025: 'n/a'" in message
    assert "'Kano' May-2026: True" in message  # True is not a price, even though 1.0 would be


@pytest.mark.parametrize("bad", ["", "   ", "1.561.22", dt.datetime(2026, 5, 1)])
def test_clean_prices_rejects_values_that_are_not_numbers(bad):
    with pytest.raises(BadPriceError):
        clean_prices(to_long(wide_table(["Lagos", bad, 1.0, 2.0])))


# A tiny alias table: transform gets a dict, so these tests need no database.
ALIASES = {"abuja": "NG-FC", "nassarawa": "NG-NA", "akwa ibom": "NG-AK", "lagos": "NG-LA"}


def clean_table(*rows: list) -> pd.DataFrame:
    """What stage 3 receives: the output of stages 1 and 2."""
    return clean_prices(to_long(wide_table(*rows)))


# Stage 3: map names


def test_map_states_resolves_each_spelling_to_its_code():
    clean = clean_table(
        ["Abuja", 1.0, 2.0, 3.0], ["Nassarawa ", 1.0, 2.0, 3.0], ["Akwa-Ibom State", 1.0, 2.0, 3.0]
    )

    mapped = map_states(clean, ALIASES)

    assert mapped["state_code"].unique().tolist() == ["NG-FC", "NG-NA", "NG-AK"]
    assert len(mapped) == 3 * 3  # no rows lost or added


def test_map_states_output_columns():
    mapped = map_states(clean_table(["Lagos", 1077.05, 1486.17, 1561.22]), ALIASES)

    assert list(mapped.columns) == ["label_raw", "state_code", "price_month", "avg_price_ngn"]
    assert mapped["avg_price_ngn"].tolist() == [1077.05, 1486.17, 1561.22]  # prices untouched


def test_map_states_reports_each_unknown_label_once():
    clean = clean_table(
        ["Lagos", 1.0, 2.0, 3.0], ["Atlantis", 1.0, 2.0, 3.0], ["Wakanda State", 1.0, 2.0, 3.0]
    )

    with pytest.raises(UnknownStateError) as err:
        map_states(clean, ALIASES)

    message = str(err.value)
    assert "2 state label(s)" in message
    assert message.count("'Atlantis'") == 1  # 3 rows, but reported once
    assert "'Wakanda State' (normalised: 'wakanda')" in message  # the row to add to the seed
    assert "Lagos" not in message


# Two spellings of one state, to make stage 4 clash on purpose.
CLASHING = {**ALIASES, "fct": "NG-FC"}


# Stage 4: duplicate keys


def test_check_unique_states_names_the_clashing_labels_once():
    mapped = map_states(
        clean_table(["Abuja", 1.0, 2.0, 3.0], ["FCT", 4.0, 5.0, 6.0], ["Lagos", 1.0, 2.0, 3.0]),
        CLASHING,
    )

    with pytest.raises(DuplicateKeyError) as err:
        check_unique_states(mapped)

    message = str(err.value)
    assert "1 state code(s)" in message
    assert "NG-FC: 'Abuja', 'FCT'" in message  # both labels, so you know what to fix
    assert message.count("NG-FC") == 1  # the clash repeats in 3 months, but it's one problem
    assert "Lagos" not in message


def test_check_unique_states_fails_even_when_prices_match():
    mapped = map_states(clean_table(["Abuja", 1.0, 2.0, 3.0], ["FCT", 1.0, 2.0, 3.0]), CLASHING)

    with pytest.raises(DuplicateKeyError):
        check_unique_states(mapped)


def test_check_unique_states_passes_distinct_states_unchanged():
    mapped = map_states(clean_table(["Abuja", 1.0, 2.0, 3.0], ["Lagos", 1.0, 2.0, 3.0]), ALIASES)

    assert check_unique_states(mapped) is mapped  # the very same table, untouched


# Stage 5: metadata


def test_add_metadata_columns_match_the_fact_table():
    mapped = map_states(clean_table(["Lagos", 1077.05, 1486.17, 1561.22]), ALIASES)

    result = add_metadata(mapped, product_code="PMS", report_vintage=MAY, source_file_id=7)

    assert list(result.columns) == STATE_COLUMNS
    # The order is whatever your migration says; the *set* of columns is fixed.
    assert set(result.columns) == {
        "product_code",
        "state_code",
        "price_month",
        "report_vintage",
        "avg_price_ngn",
        "source_file_id",
    }
    assert "label_raw" not in result.columns  # it has done its job by now


def test_add_metadata_is_the_same_on_every_row():
    mapped = map_states(clean_table(["Lagos", 1.0, 2.0, 3.0], ["Abuja", 4.0, 5.0, 6.0]), ALIASES)

    result = add_metadata(mapped, product_code="PMS", report_vintage=MAY, source_file_id=7)

    assert len(result) == len(mapped)  # no rows lost or added
    assert set(result["product_code"]) == {"PMS"}
    assert set(result["report_vintage"]) == {MAY}
    assert set(result["source_file_id"]) == {7}


def test_add_metadata_does_not_change_its_input():
    mapped = map_states(clean_table(["Lagos", 1.0, 2.0, 3.0]), ALIASES)
    before = mapped.copy()

    add_metadata(mapped, product_code="PMS", report_vintage=MAY, source_file_id=7)

    pd.testing.assert_frame_equal(mapped, before)  # assign returns a new table


# Stage 6: aggregate rows

ZONES = [
    ["North Central", 1500.1],
    ["North East", 1510.2],
    ["North West", 1520.3],
    ["South East", 1530.4],
    ["South South", 1540.5],
    ["South West", 1550.6],
]


def zone_table(*rows: list) -> pd.DataFrame:
    """Same shape as RawReport.zones: zone_raw + one price (current month only)."""
    return pd.DataFrame(list(rows), columns=["zone_raw", "price_raw"])


def test_zone_names_are_the_six_canonical_names():
    # These must match the CHECK constraint on area, exactly (spelling and capitals).
    assert set(ZONE_NAMES.values()) == {z[0] for z in ZONES}
    assert all(key == key.lower() for key in ZONE_NAMES)  # keys are normalised forms


def test_national_rows_gives_three_national_rows():
    result = national_rows(wide_table(["AVERAGE", 1027.76, 1532.93, 1596.25]))

    assert list(result.columns) == ["price_month", "avg_price_ngn", "level", "area"]
    assert len(result) == 3
    assert set(result["level"]) == {"national"}
    assert set(result["area"]) == {"Nigeria"}
    assert result["price_month"].tolist() == [MAY_25, APR, MAY]
    assert result["avg_price_ngn"].tolist() == [1027.76, 1532.93, 1596.25]


def test_national_rows_rejects_a_bad_price():
    with pytest.raises(BadPriceError):
        national_rows(wide_table(["AVERAGE", 1027.76, "n/a", 1596.25]))


def test_zone_rows_maps_odd_spellings_to_canonical_names():
    result = zone_rows(zone_table(["NORTH-CENTRAL", 1500.1], [" south south ", 1540.5]), MAY)

    assert result["area"].tolist() == ["North Central", "South South"]
    assert set(result["level"]) == {"zone"}


def test_zone_rows_are_for_the_report_month_only():
    result = zone_rows(zone_table(*ZONES), MAY)

    assert list(result.columns) == ["price_month", "avg_price_ngn", "level", "area"]
    assert len(result) == 6
    assert (result["price_month"] == MAY).all()  # zones have no history in the file
    assert result["avg_price_ngn"].tolist() == [z[1] for z in ZONES]


def test_zone_rows_cleans_text_prices():
    result = zone_rows(zone_table(["North East", "₦1,510.20 "]), MAY)

    assert result["avg_price_ngn"].tolist() == [1510.2]


def test_zone_rows_reports_an_unknown_zone():
    with pytest.raises(UnknownZoneError) as err:
        zone_rows(zone_table(["North East", 1.0], ["Middle Belt", 2.0]), MAY)

    message = str(err.value)
    assert "1 zone label(s)" in message
    assert "'Middle Belt' (normalised: 'middle belt')" in message
    assert "North East" not in message  # only the bad label is listed


def test_zone_rows_rejects_two_labels_for_one_zone():
    # Extract guarantees 6 rows, so a repeated zone means another zone is missing.
    with pytest.raises(DuplicateKeyError) as err:
        zone_rows(zone_table(["North East", 1.0], ["north-east", 2.0]), MAY)

    assert "North East" in str(err.value)


def fake_report() -> SimpleNamespace:
    """The three RawReport fields that build_aggregates reads, without opening an xlsx."""
    return SimpleNamespace(
        national=wide_table(["AVERAGE", 1027.76, 1532.93, 1596.25]),
        zones=zone_table(*ZONES),
        report_month=MAY,
    )


def test_build_aggregates_gives_three_national_and_six_zone_rows():
    result = build_aggregates(fake_report(), product_code="PMS", source_file_id=7)

    assert len(result) == 9
    assert (result["level"] == "national").sum() == 3
    assert (result["level"] == "zone").sum() == 6
    assert result.index.tolist() == list(range(9))  # concat renumbered the rows


def test_build_aggregates_columns_match_the_fact_table():
    result = build_aggregates(fake_report(), product_code="PMS", source_file_id=7)

    assert list(result.columns) == AGGREGATE_COLUMNS
    assert set(result.columns) == {
        "product_code",
        "level",
        "area",
        "price_month",
        "report_vintage",
        "avg_price_ngn",
        "source_file_id",
    }


def test_build_aggregates_metadata_is_the_same_on_every_row():
    result = build_aggregates(fake_report(), product_code="PMS", source_file_id=7)

    assert set(result["product_code"]) == {"PMS"}
    assert set(result["source_file_id"]) == {7}
    assert set(result["report_vintage"]) == {MAY}  # taken from the report, not passed in


def test_build_aggregates_price_month_has_one_type():
    # National months come from the header dates, zone months from report_month.
    # If they differ in type, concat quietly makes a mixed column.
    result = build_aggregates(fake_report(), product_code="PMS", source_file_id=7)

    assert set(result["price_month"].map(type)) == {dt.date}


def test_build_aggregates_keys_are_unique():
    result = build_aggregates(fake_report(), product_code="PMS", source_file_id=7)

    key = ["product_code", "level", "area", "price_month", "report_vintage"]
    assert not result.duplicated(subset=key).any()


def test_build_aggregates_passes_errors_through():
    report = fake_report()
    report.zones = zone_table(["Middle Belt", 1.0])

    with pytest.raises(UnknownZoneError):
        build_aggregates(report, product_code="PMS", source_file_id=7)


def report_with(*state_rows) -> SimpleNamespace:
    return SimpleNamespace(
        states=wide_table(*state_rows),
        national=wide_table(["AVERAGE", 1027.76, 1532.93, 1596.25]),
        zones=zone_table(*ZONES),
        report_month=MAY,
    )


def test_transform_report_gives_both_fact_table_shapes():
    report = report_with(["Lagos", 1.0, 2.0, 3.0], ["Abuja", 4.0, 5.0, 6.0])

    result = transform_report(report, ALIASES, product_code="PMS", source_file_id=7)

    assert isinstance(result, TransformedReport)
    assert len(result.states) == 2 * 3
    assert len(result.aggregates) == 9
    assert list(result.states.columns) == STATE_COLUMNS
    assert list(result.aggregates.columns) == AGGREGATE_COLUMNS


def test_transform_report_uses_one_vintage_and_one_file_for_both_tables():
    result = transform_report(
        report_with(["Lagos", 1.0, 2.0, 3.0]), ALIASES, product_code="PMS", source_file_id=7
    )

    for table in (result.states, result.aggregates):
        assert set(table["report_vintage"]) == {MAY}
        assert set(table["source_file_id"]) == {7}


def test_transform_report_stops_on_an_unknown_state():
    with pytest.raises(UnknownStateError):
        transform_report(
            report_with(["Atlantis", 1.0, 2.0, 3.0]), ALIASES, product_code="PMS", source_file_id=7
        )


def test_transform_report_stops_on_clashing_labels():
    report = report_with(["Abuja", 1.0, 2.0, 3.0], ["FCT", 1.0, 2.0, 3.0])

    with pytest.raises(DuplicateKeyError):
        transform_report(report, CLASHING, product_code="PMS", source_file_id=7)


def test_transform_report_stops_on_a_bad_price():
    with pytest.raises(BadPriceError):
        transform_report(
            report_with(["Lagos", "n/a", 2.0, 3.0]), ALIASES, product_code="PMS", source_file_id=7
        )
