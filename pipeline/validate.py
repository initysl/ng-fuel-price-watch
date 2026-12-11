"""Validate: are well-formed numbers believable?

Pure: tables in, findings out. No database, no files. The runner fetches anything this needs
(zone membership, earlier editions) and passes it in.
"""

from dataclasses import dataclass

import pandas as pd
import pandera.pandas as pa

from pipeline import config

ERROR, WARN = "ERROR", "WARN"

_EPS = 1e-9  # float fuzz, so a difference of exactly the tolerance still passes
_MAX_LISTED = 10  # findings list at most this many offenders; the rest are counted


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    message: str


def has_errors(findings: list[Finding]) -> bool:
    return any(f.severity == ERROR for f in findings)


def _capped(lines: list[str]) -> str:
    shown = lines[:_MAX_LISTED]
    if len(lines) > _MAX_LISTED:
        shown.append(f"  ... and {len(lines) - _MAX_LISTED} more")
    return "\n".join(shown)


# Shape: right columns, right types, no nulls

STATE_SCHEMA = pa.DataFrameSchema(
    {
        "product_code": pa.Column(str, nullable=False),
        "state_code": pa.Column(str, nullable=False),
        "price_month": pa.Column(object, nullable=False),
        "report_vintage": pa.Column(object, nullable=False),
        "avg_price_ngn": pa.Column(float, nullable=False),
        "source_file_id": pa.Column(int, nullable=False),
    },
    strict=True,  # an unexpected extra column is a finding too
)

AGGREGATE_SCHEMA = pa.DataFrameSchema(
    {
        "product_code": pa.Column(str, nullable=False),
        "level": pa.Column(str, nullable=False),
        "area": pa.Column(str, nullable=False),
        "price_month": pa.Column(object, nullable=False),
        "report_vintage": pa.Column(object, nullable=False),
        "avg_price_ngn": pa.Column(float, nullable=False),
        "source_file_id": pa.Column(int, nullable=False),
    },
    strict=True,
)


def check_schema(df: pd.DataFrame, schema: pa.DataFrameSchema, name: str) -> list[Finding]:
    """lazy=True collects every failure into one SchemaErrors instead of stopping at the first."""
    try:
        schema.validate(df, lazy=True)
    except pa.errors.SchemaErrors as exc:
        cases = exc.failure_cases
        lines = [f"  {r.column}: {r.check} (got {r.failure_case!r})" for r in cases.itertuples()]
        message = f"{name}: {len(cases)} schema problem(s):\n" + _capped(lines)
        return [Finding("schema", ERROR, message)]
    return []


# Rules on the file itself


def check_completeness(states: pd.DataFrame) -> list[Finding]:
    """Exactly EXPECTED_STATES distinct states in every month."""
    counts = states.groupby("price_month")["state_code"].nunique()
    bad = counts[counts != config.EXPECTED_STATES]
    if bad.empty:
        return []
    lines = [f"  {month:%b-%Y}: {n} states" for month, n in bad.items()]
    message = f"expected {config.EXPECTED_STATES} states per month:\n" + _capped(lines)
    return [Finding("completeness", ERROR, message)]


def check_price_band(df: pd.DataFrame, who: str) -> list[Finding]:
    """Every price inside the plausible band. ``who`` names the column that identifies a row."""
    bad = df[~df["avg_price_ngn"].between(config.PRICE_MIN, config.PRICE_MAX)]
    if bad.empty:
        return []
    lines = [
        f"  {w} {m:%b-%Y}: {p:,.2f}"
        for w, m, p in zip(bad[who], bad["price_month"], bad["avg_price_ngn"], strict=True)
    ]
    band = f"{config.PRICE_MIN:,.0f}-{config.PRICE_MAX:,.0f}"
    message = f"{len(bad)} price(s) outside {band}:\n" + _capped(lines)
    return [Finding("price_band", ERROR, message)]


def check_national_mean(states: pd.DataFrame, aggregates: pd.DataFrame) -> list[Finding]:
    """The published national average is the plain mean of the states (57 of 57 releases)."""
    national = aggregates[aggregates["level"] == "national"].set_index("price_month")
    national = national["avg_price_ngn"]
    means = states.groupby("price_month")["avg_price_ngn"].mean()
    diff = (means - national).abs().dropna()
    bad = diff[diff > config.PRICE_TOLERANCE + _EPS]
    if bad.empty:
        return []
    lines = [
        f"  {m:%b-%Y}: mean of states {means[m]:,.2f}, published {national[m]:,.2f}"
        for m in bad.index
    ]
    message = "national average is not the mean of the states:\n" + _capped(lines)
    return [Finding("national_mean", ERROR, message)]


def check_zone_means(
    states: pd.DataFrame, aggregates: pd.DataFrame, zone_of: dict[str, str]
) -> list[Finding]:
    """Zone means (from our own zone list) vs every published zone/month value.

    One zone off in a month is a WARN (NBS made one real arithmetic mistake). Two or more off
    in the same month is an ERROR: that pattern means state labels are misaligned.
    """
    published = aggregates[aggregates["level"] == "zone"]
    lines: list[str] = []
    most_off_in_month = 0
    for month in sorted(states["price_month"].unique()):
        month_states = states[states["price_month"] == month]
        computed = month_states.groupby(month_states["state_code"].map(zone_of))[
            "avg_price_ngn"
        ].mean()
        month_published = published[published["price_month"] == month].set_index("area")[
            "avg_price_ngn"
        ]
        off = (computed - month_published).abs().dropna()
        off = off[off > config.PRICE_TOLERANCE + _EPS]
        most_off_in_month = max(most_off_in_month, len(off))
        lines.extend(
            f"  {month:%b-%Y} · {zone}: mean of states {computed[zone]:,.2f}, "
            f"published {month_published[zone]:,.2f}"
            for zone in off.index
        )
    if not lines:
        return []
    severity = ERROR if most_off_in_month >= config.ZONE_MISMATCH_ERROR_AT else WARN
    message = (
        f"{len(lines)} zone/month average(s) differ from the mean of their states:\n"
        + _capped(lines)
    )
    return [Finding("zone_mean", severity, message)]


def check_month_on_month(states: pd.DataFrame) -> list[Finding]:
    """A state's price moved by more than MOM_MAX_CHANGE between last month and this month.

    Every file carries last month's column, so no database is needed. A big move is real but
    rare, so it is a WARN.
    """
    vintage = states["report_vintage"].iloc[0]
    previous = (pd.Timestamp(vintage) - pd.DateOffset(months=1)).date()
    wide = states.pivot(index="state_code", columns="price_month", values="avg_price_ngn")
    if previous not in wide.columns or vintage not in wide.columns:
        return []
    change = (wide[vintage] - wide[previous]) / wide[previous]
    jumped = change[change.abs() > config.MOM_MAX_CHANGE]
    if jumped.empty:
        return []
    lines = [
        f"  {code}: {pct:+.1%} ({wide.at[code, previous]:,.2f} -> {wide.at[code, vintage]:,.2f})"
        for code, pct in jumped.items()
    ]
    message = (
        f"{len(jumped)} state(s) moved more than {config.MOM_MAX_CHANGE:.0%} in a month:\n"
        + _capped(lines)
    )
    return [Finding("month_on_month", WARN, message)]


# Rule that needs earlier editions


def check_revisions(states: pd.DataFrame, earlier: pd.DataFrame | None) -> list[Finding]:
    """A value differs from an earlier edition of the same (state, month).

    NBS has never revised a number, so any change is a signal. One revised value is a WARN.
    More than REVISION_MAX_STATES states changed in one month is an ERROR (an edited file
    changed 36 of 36). ``earlier`` has state_code, price_month, avg_price_ngn.
    """
    if earlier is None or earlier.empty:
        return []
    earlier = earlier[["state_code", "price_month", "avg_price_ngn"]]
    merged = states.merge(earlier, on=["state_code", "price_month"], suffixes=("_new", "_old"))
    moved = (merged["avg_price_ngn_new"] - merged["avg_price_ngn_old"]).abs()
    changed = merged[moved > config.PRICE_TOLERANCE + _EPS]
    changed = changed.drop_duplicates(["state_code", "price_month"])
    if changed.empty:
        return []
    per_month = changed.groupby("price_month").size()
    severity = ERROR if per_month.max() > config.REVISION_MAX_STATES else WARN
    lines = [f"  {month:%b-%Y}: {n} state(s) changed" for month, n in per_month.items()]
    message = f"{len(changed)} value(s) differ from an earlier edition:\n" + _capped(lines)
    return [Finding("revision", severity, message)]


# Everything together


def validate_report(
    states: pd.DataFrame,
    aggregates: pd.DataFrame,
    *,
    zone_of: dict[str, str],
    earlier: pd.DataFrame | None = None,
) -> list[Finding]:
    """Run every rule and return all findings, so one run shows every problem.

    The caller decides what to do: stop on ``has_errors``, record the WARNs.
    ``zone_of`` maps state_code -> zone name (from core.dim_state).
    """
    findings = check_schema(states, STATE_SCHEMA, "states")
    findings += check_schema(aggregates, AGGREGATE_SCHEMA, "aggregates")
    if findings:
        return findings  # every other rule assumes the right columns exist

    findings += check_completeness(states)
    findings += check_price_band(states, "state_code")
    findings += check_price_band(aggregates, "area")
    findings += check_national_mean(states, aggregates)
    findings += check_zone_means(states, aggregates, zone_of)
    findings += check_month_on_month(states)
    findings += check_revisions(states, earlier)
    return findings
