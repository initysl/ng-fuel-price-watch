import re
from dataclasses import dataclass
from datetime import date

import pandas as pd

_STATE_WORD = re.compile(r"\bstate\b")
_SEPARATORS = re.compile(r"[-,.]")


def normalise_state_name(name: str) -> str:
    """Normalise a raw state label for lookup in ``core.state_alias``.

    Lower-case, hyphens/commas/full stops to spaces, drop the word "state", collapse whitespace:
    ``"  Akwa-Ibom State "`` -> ``"akwa ibom"``.
    """
    s = _SEPARATORS.sub(" ", name.lower())
    s = _STATE_WORD.sub(" ", s)
    return " ".join(s.split())


# Stage 1: wide -> long


def to_long(wide: pd.DataFrame) -> pd.DataFrame:
    """One row per (label, month): ``label_raw | price_month | price_raw``.

    Takes a ``RawReport.states`` or ``RawReport.national`` table, whose columns are
    ``label_raw`` plus one column per month (already dates, from extract). Every month column
    becomes rows: 37 states x 3 months = 111 rows; the AVERAGE row gives 3.
    Values stay raw: names unmapped, prices unchecked.
    """
    return wide.melt(id_vars="label_raw", var_name="price_month", value_name="price_raw")


# Stage 2: clean numbers

_PRICE_JUNK = re.compile(r"[₦,\s]")  # naira sign, thousands separators, stray spaces


class BadPriceError(ValueError):
    """A price cell isn't a number. The message lists every bad cell, not just the first."""


def _strip_text(value):
    """Remove the junk characters from text; leave numbers (and everything else) alone."""
    return _PRICE_JUNK.sub("", value) if isinstance(value, str) else value


def clean_prices(long: pd.DataFrame) -> pd.DataFrame:
    """Make ``price_raw`` a numeric ``avg_price_ngn``: ``label_raw | price_month | avg_price_ngn``.

    Text like ``"₦1,561.22 "`` becomes ``1561.22``; numbers pass through at full precision (D4).
    Anything that still isn't a number (empty text, ``"n/a"``, a date, True/False) raises
    BadPriceError naming each bad cell. Whether a number is *plausible* is Step 6's job.
    """
    raw = long["price_raw"]
    prices = pd.to_numeric(raw.map(_strip_text), errors="coerce")
    bad = prices.isna() | raw.map(lambda v: isinstance(v, bool))  # to_numeric turns True into 1.0
    if bad.any():
        cells = [
            f"  {row.label_raw!r} {row.price_month:%b-%Y}: {row.price_raw!r}"
            for row in long[bad].itertuples()
        ]
        raise BadPriceError(f"{len(cells)} price cell(s) are not numbers:\n" + "\n".join(cells))
    return long.drop(columns="price_raw").assign(avg_price_ngn=prices.astype("float64"))


# Stage 3: map names


class UnknownStateError(ValueError):
    """A state label isn't in ``core.state_alias``. The message lists every unknown label once."""


def map_states(clean: pd.DataFrame, aliases: dict[str, str]) -> pd.DataFrame:
    """Add ``state_code``: ``label_raw | state_code | price_month | avg_price_ngn``.

    ``aliases`` maps normalised names to codes, as in ``core.state_alias``
    (``"abuja" -> "NG-FC"``). It is passed in so transform never touches the database.
    An unknown label raises UnknownStateError: add its normalised name to
    ``seeds/state_alias.csv`` (only once you've confirmed which state it is) and rerun.
    """
    normalised = clean["label_raw"].map(normalise_state_name)
    codes = normalised.map(aliases)  # a missing key gives NaN, not an error
    unknown = codes.isna()
    if unknown.any():
        labels = dict.fromkeys(clean.loc[unknown, "label_raw"])  # each label once, in file order
        lines = [f"  {label!r} (normalised: {normalise_state_name(label)!r})" for label in labels]
        raise UnknownStateError(
            f"{len(labels)} state label(s) not in state_alias:\n" + "\n".join(lines)
        )
    # label_raw stays so stage 4 can name clashing labels; stage 5 sets the final columns.
    return clean.assign(state_code=codes)[
        ["label_raw", "state_code", "price_month", "avg_price_ngn"]
    ]


# Stage 4: duplicate keys


class DuplicateKeyError(ValueError):
    """Two rows share a (state_code, price_month): usually two labels mapped to one state."""


def check_unique_states(mapped: pd.DataFrame) -> pd.DataFrame:
    """Raise if any (state_code, price_month) appears twice; otherwise return ``mapped`` unchanged.

    A clash means two raw labels resolved to one state (``"Abuja"`` and ``"FCT"`` both
    ``NG-FC``), so another state has no row. It fails even if the prices match: it's a mapping
    mistake, whatever the numbers say. Each clash is reported once, by state code, with its labels.
    """
    dupe = mapped.duplicated(subset=["state_code", "price_month"], keep=False)
    if dupe.any():
        # Group by code alone: a clash repeats in every month, but it's one problem.
        labels = mapped[dupe].groupby("state_code", sort=False)["label_raw"].unique()
        lines = [f"  {code}: {', '.join(map(repr, names))}" for code, names in labels.items()]
        raise DuplicateKeyError(
            f"{len(lines)} state code(s) appear more than once (check state_alias):\n"
            + "\n".join(lines)
        )
    return mapped


# Stage 5: metadata


STATE_COLUMNS = [
    "product_code",
    "state_code",
    "report_vintage",
    "price_month",
    "avg_price_ngn",
    "source_file_id",
]


def add_metadata(
    df, *, product_code: str, report_vintage: date, source_file_id: int
) -> pd.DataFrame:
    """Add the product code,report_vintage, and source file ID to the mapped table.

    Returns a new DataFrame with the columns in the order of fact table.
    """
    return df.assign(
        product_code=product_code, report_vintage=report_vintage, source_file_id=source_file_id
    )[STATE_COLUMNS]


# Stage 6: aggregate rows


ZONE_NAMES = {
    "north central": "North Central",
    "north east": "North East",
    "north west": "North West",
    "south east": "South East",
    "south south": "South South",
    "south west": "South West",
}


def national_rows(national: pd.DataFrame) -> pd.DataFrame:
    """Turn the AVERAGE row into 3 national rows for the aggregate fact table."""
    long = to_long(national)
    clean = clean_prices(long)
    return clean.drop(columns="label_raw").assign(level="national", area="Nigeria")


class UnknownZoneError(ValueError):
    """A zone label isn't one of the six geopolitical zones. Lists every unknown label once."""


def zone_rows(zones: pd.DataFrame, report_month: date) -> pd.DataFrame:
    """Turn source zone rows into aggregate rows, retaining every supplied month."""
    if {"zone_raw", "price_raw"}.issubset(zones.columns):
        # PMS publishes its six zone figures for the current month in a side table.
        renamed = zones.rename(columns={"zone_raw": "label_raw"}).assign(price_month=report_month)
    else:
        # AGO includes each zone row in the main table with all three report months.
        label_col = "zone_raw" if "zone_raw" in zones.columns else "label_raw"
        wide = zones.rename(columns={label_col: "label_raw"})
        renamed = wide.melt(id_vars="label_raw", var_name="price_month", value_name="price_raw")
    clean = clean_prices(renamed)

    areas = clean["label_raw"].map(normalise_state_name).map(ZONE_NAMES)
    unknown = areas.isna()
    if unknown.any():
        labels = dict.fromkeys(clean.loc[unknown, "label_raw"])  # each label once, in file order
        lines = [f"  {label!r} (normalised: {normalise_state_name(label)!r})" for label in labels]
        raise UnknownZoneError(f"{len(labels)} zone label(s) not recognised:\n" + "\n".join(lines))

    duplicate_keys = pd.DataFrame({"area": areas, "price_month": clean["price_month"]})
    duplicated = duplicate_keys.duplicated()
    if duplicated.any():
        repeated = sorted(duplicate_keys.loc[duplicated, "area"].unique())
        raise DuplicateKeyError(
            f"{len(repeated)} duplicate zone/month key(s) appear:\n"
            + "\n".join(f"  {label!r}" for label in repeated)
        )

    return clean.drop(columns="label_raw").assign(level="zone", area=areas)


# Stage 6: aggregate rows


AGGREGATE_COLUMNS = [
    "product_code",
    "level",
    "area",
    "price_month",
    "report_vintage",
    "avg_price_ngn",
    "source_file_id",
]


def build_aggregates(report, *, product_code: str, source_file_id: int) -> pd.DataFrame:
    """Build the 9 rows for ``core.fact_fuel_price_aggregate``: 3 national + 6 zone."""
    national = national_rows(report.national)
    zones = zone_rows(report.zones, report.report_month)
    stacked = pd.concat([national, zones], ignore_index=True)
    return stacked.assign(
        product_code=product_code,
        report_vintage=report.report_month,
        source_file_id=source_file_id,
    )[AGGREGATE_COLUMNS]


# Finialize step 5


@dataclass(frozen=True)
class TransformedReport:
    states: pd.DataFrame  # 111 rows, shaped like core.fact_fuel_price_state
    aggregates: pd.DataFrame  # 9 rows, shaped like core.fact_fuel_price_aggregate


def transform_report(
    report, aliases: dict[str, str], *, product_code: str, source_file_id: int
) -> TransformedReport:
    """Transform a RawReport into the two fact tables.

    Raises BadPriceError, UnknownStateError, DuplicateKeyError, or UnknownZoneError
    if any of the checks fail.
    """
    states = clean_prices(to_long(report.states))
    states = check_unique_states(map_states(states, aliases))
    states = add_metadata(
        states,
        product_code=product_code,
        report_vintage=report.report_month,  # same source as build_aggregates
        source_file_id=source_file_id,
    )
    aggregates = build_aggregates(report, product_code=product_code, source_file_id=source_file_id)
    return TransformedReport(states, aggregates)
