"""Runner (dry run): take each pending file through verify -> extract -> transform -> validate.

Writes nothing. Step 7 adds the load: the same loop then writes the rows instead of printing.

    uv run python -m pipeline.run

Pure core, thin shell: extract, transform and validate decide; this module only talks to the
database and the file system, and calls them in order.
"""

import sys

import pandas as pd
from sqlalchemy import text

from pipeline.acquire import RawFileModifiedError, pending_files, verify_raw_file
from pipeline.db import get_engine
from pipeline.extract.excel import extract_report
from pipeline.transform import transform_report
from pipeline.validate import ERROR, WARN, has_errors, validate_report

PRODUCT = "PMS"


def read_aliases(engine) -> dict[str, str]:
    """Normalised alias -> state_code, read once per run."""
    sql = text("SELECT alias_normalised, state_code FROM core.state_alias")
    with engine.connect() as conn:
        return {r["alias_normalised"]: r["state_code"] for r in conn.execute(sql).mappings()}


def read_zone_of(engine) -> dict[str, str]:
    """state_code -> geopolitical zone, for the zone-mean check."""
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT state_code, zone FROM core.dim_state")).mappings()
        return {r["state_code"]: r["zone"] for r in rows}


def run_file(pending, aliases, zone_of, earlier):
    """One file through every step. Returns (transformed report, validation findings)."""
    verify_raw_file(pending.path, pending.sha256)  # the file must still match its logged hash
    report = extract_report(pending.path)
    if report.report_month != pending.report_vintage:
        raise ValueError(
            f"{pending.file_name}: header month is {report.report_month} but acquire "
            f"logged {pending.report_vintage}"
        )
    result = transform_report(report, aliases, product_code=PRODUCT, source_file_id=pending.file_id)
    findings = validate_report(result.states, result.aggregates, zone_of=zone_of, earlier=earlier)
    return result, findings


def main() -> int:
    engine = get_engine()
    try:  # a dry run only reads; Step 7 keeps the engine open for the load
        aliases, zone_of = read_aliases(engine), read_zone_of(engine)
        pending = pending_files(engine)
    finally:
        engine.dispose()

    # Oldest report month first: the history rules compare each file with the ones before it.
    files = sorted(pending, key=lambda f: f.report_vintage)  # type: ignore
    if not files:
        print("Nothing pending.")
        return 0

    # Nothing is loaded in a dry run, so keep earlier files' state rows in memory for the
    # revision rule. Step 7 replaces this with a query on core.fact_fuel_price_state.
    seen: list[pd.DataFrame] = []

    for pending in files:
        earlier = pd.concat(seen, ignore_index=True) if seen else None
        try:
            result, findings = run_file(pending, aliases, zone_of, earlier)
        # Stop on the first failure: later files depend on earlier ones. Every pipeline error
        # is a ValueError (layout, price, state, duplicate, zone) except RawFileModifiedError;
        # anything else is a bug, so let it raise with its traceback.
        except (ValueError, RawFileModifiedError) as exc:
            print(f"FAILED {pending.file_name}: {type(exc).__name__}: {exc}")
            return 1

        errors = sum(f.severity == ERROR for f in findings)
        warnings = sum(f.severity == WARN for f in findings)
        print(
            f"{pending.report_vintage:%Y-%m}  {pending.file_name}: "
            f"states={len(result.states)} aggregates={len(result.aggregates)} "
            f"errors={errors} warnings={warnings}"
        )
        for finding in findings:
            print(f"  {finding.severity} [{finding.rule}] {finding.message}")

        if has_errors(findings):
            return 1
        seen.append(result.states[["state_code", "price_month", "avg_price_ngn"]])

    return 0


if __name__ == "__main__":
    sys.exit(main())
