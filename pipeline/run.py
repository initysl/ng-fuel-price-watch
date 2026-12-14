"""Runner: take each pending file through verify -> extract -> transform -> validate -> load.

    uv run python -m pipeline.run             # process every pending file
    uv run python -m pipeline.run --dry-run   # everything except the load; writes nothing

Pure core, thin shell: extract, transform and validate decide; this module only talks to the
database and the file system, and calls them in order. It stops at the first failure, because
later files are compared with earlier ones. ``process`` returns a RunResult, which the Prefect
flow (pipeline/flows/monthly.py) turns into an email.
"""

import argparse
import sys
from datetime import date

import pandas as pd
from sqlalchemy import text

from pipeline.acquire import RawFileModifiedError, pending_files, verify_raw_file
from pipeline.db import get_engine
from pipeline.extract.excel import extract_product_report
from pipeline.load import load_report, mark_failed
from pipeline.results import (
    FAILED,
    LOADED,
    VALIDATED,
    FileOutcome,
    RunResult,
    summarise_report,
)
from pipeline.transform import transform_report
from pipeline.validate import ERROR, WARN, has_errors, validate_report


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


def read_state_names(engine) -> dict[str, str]:
    """state_code -> state name, for the success email."""
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT state_code, state_name FROM core.dim_state")).mappings()
        return {r["state_code"]: r["state_name"] for r in rows}


def read_earlier_editions(engine, pending, product: str) -> pd.DataFrame:
    """State rows already loaded from OTHER files, up to this file's report month.

    The revision rule compares this file with them. Same-vintage rows from another file are
    included on purpose: the primary key has no file in it, so a re-issued report for the same
    month would overwrite them, and the rule should flag that first. ``::float8`` because
    numeric comes back as Decimal, which can't be subtracted from the file's floats.
    """
    sql = text(
        """
        SELECT state_code, price_month, avg_price_ngn::float8 AS avg_price_ngn
          FROM core.fact_fuel_price_state
         WHERE product_code = :product
           AND report_vintage <= :vintage
           AND source_file_id <> :file_id
        """
    )
    params = {"product": product, "vintage": pending.report_vintage, "file_id": pending.file_id}
    with engine.connect() as conn:
        rows = conn.execute(sql, params).all()
    return pd.DataFrame(rows, columns=["state_code", "price_month", "avg_price_ngn"])


def run_file(pending, aliases, zone_of, earlier, product: str):
    """One file through every step before the load. Returns (transformed, findings)."""
    verify_raw_file(pending.path, pending.sha256)  # the file must still match its logged hash
    report = extract_product_report(pending.path, product)
    if report.report_month != pending.report_vintage:
        raise ValueError(
            f"{pending.file_name}: header month is {report.report_month} but acquire "
            f"logged {pending.report_vintage}"
        )
    result = transform_report(report, aliases, product_code=product, source_file_id=pending.file_id)
    findings = validate_report(result.states, result.aggregates, zone_of=zone_of, earlier=earlier)
    return result, findings


def error_summary(findings) -> str:
    lines = [f"[{f.rule}] {f.message}" for f in findings if f.severity == ERROR]
    return "validation failed:\n" + "\n".join(lines)


def failed_outcome(pending, message: str) -> FileOutcome:
    return FileOutcome(
        file_name=pending.file_name,
        report_month=pending.report_vintage,
        status=FAILED,
        error=message,
    )


def fail(engine, pending, message: str, *, dry_run: bool) -> FileOutcome:
    """Report a failed file. Unless dry-running, record it in the log so the reason is kept."""
    print(f"FAILED {pending.file_name}: {message}")
    if not dry_run:
        mark_failed(engine, pending.file_id, message)
    return failed_outcome(pending, message)


def process(engine, *, dry_run: bool, product: str = "PMS") -> RunResult:
    aliases, zone_of = read_aliases(engine), read_zone_of(engine)
    state_names = read_state_names(engine)

    # Oldest report month first: the history rules compare each file with the ones before it.
    files = sorted(
        pending_files(engine, product),
        key=lambda f: (f.report_vintage is None, f.report_vintage or date.min),
    )
    if not files:
        print("Nothing pending.")
        return RunResult(())

    outcomes: list[FileOutcome] = []
    for pending in files:
        if pending.report_vintage is None:
            message = "ValueError: pending file has no report month"
            outcomes.append(fail(engine, pending, message, dry_run=dry_run))
            break

        # In a dry run nothing is loaded, so only files loaded by earlier runs are compared.
        earlier = read_earlier_editions(engine, pending, product)
        try:
            result, findings = run_file(pending, aliases, zone_of, earlier, product)
        except RawFileModifiedError as exc:
            # The file must be restored, not marked failed: leave its log row as it is.
            print(f"FAILED {pending.file_name}: {exc}")
            outcomes.append(failed_outcome(pending, f"{type(exc).__name__}: {exc}"))
            break
        except ValueError as exc:  # layout, price, state, duplicate, zone, month mismatch
            message = f"{type(exc).__name__}: {exc}"
            outcomes.append(fail(engine, pending, message, dry_run=dry_run))
            break
        # Anything else is a bug: let it raise with its traceback.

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
            outcomes.append(fail(engine, pending, error_summary(findings), dry_run=dry_run))
            break

        rows = 0
        if not dry_run:
            rows = load_report(
                engine,
                file_id=pending.file_id,
                path=pending.path,
                sha256=pending.sha256,
                states=result.states,
                aggregates=result.aggregates,
                findings=findings,
            )
            print(f"  loaded {rows} rows")

        outcomes.append(
            FileOutcome(
                file_name=pending.file_name,
                report_month=pending.report_vintage,
                status=VALIDATED if dry_run else LOADED,
                rows_loaded=rows,
                findings=tuple(findings),  # no ERRORs here, so these are the WARNs
                summary=summarise_report(result.states, pending.report_vintage, state_names),
            )
        )

    return RunResult(tuple(outcomes))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process pending files for a supported product.")
    parser.add_argument("--dry-run", action="store_true", help="validate only; write nothing")
    parser.add_argument("--product", choices=("PMS", "AGO", "DPK"), default="PMS")
    args = parser.parse_args(argv)

    engine = get_engine()
    try:
        result = process(engine, dry_run=args.dry_run, product=args.product)
    finally:
        engine.dispose()
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
