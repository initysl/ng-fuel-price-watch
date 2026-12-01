"""Runner: take each pending file through verify -> extract -> transform -> validate -> load.

    uv run python -m pipeline.run             # process every pending file
    uv run python -m pipeline.run --dry-run   # everything except the load; writes nothing

Pure core, thin shell: extract, transform and validate decide; this module only talks to the
database and the file system, and calls them in order. It stops at the first failure, because
later files are compared with earlier ones.
"""

import argparse
import sys

import pandas as pd
from sqlalchemy import text

from pipeline.acquire import RawFileModifiedError, pending_files, verify_raw_file
from pipeline.db import get_engine
from pipeline.extract.excel import extract_report
from pipeline.load import load_report, mark_failed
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


def read_earlier_editions(engine, pending) -> pd.DataFrame:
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
    params = {"product": PRODUCT, "vintage": pending.report_vintage, "file_id": pending.file_id}
    with engine.connect() as conn:
        rows = conn.execute(sql, params).all()
    return pd.DataFrame(rows, columns=["state_code", "price_month", "avg_price_ngn"])


def run_file(pending, aliases, zone_of, earlier):
    """One file through every step before the load. Returns (transformed, findings)."""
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


def error_summary(findings) -> str:
    lines = [f"[{f.rule}] {f.message}" for f in findings if f.severity == ERROR]
    return "validation failed:\n" + "\n".join(lines)


def fail(engine, pending, message: str, *, dry_run: bool) -> int:
    """Report a failed file. Unless dry-running, record it in the log so the reason is kept."""
    print(f"FAILED {pending.file_name}: {message}")
    if not dry_run:
        mark_failed(engine, pending.file_id, message)
    return 1


def process(engine, *, dry_run: bool) -> int:
    aliases, zone_of = read_aliases(engine), read_zone_of(engine)

    # Oldest report month first: the history rules compare each file with the ones before it.
    files = sorted(pending_files(engine), key=lambda f: f.report_vintage)  # type: ignore
    if not files:
        print("Nothing pending.")
        return 0

    for pending in files:
        # In a dry run nothing is loaded, so only files loaded by earlier runs are compared.
        earlier = read_earlier_editions(engine, pending)
        try:
            result, findings = run_file(pending, aliases, zone_of, earlier)
        except RawFileModifiedError as exc:
            # The file must be restored, not marked failed: leave its log row as it is.
            print(f"FAILED {pending.file_name}: {exc}")
            return 1
        except ValueError as exc:  # layout, price, state, duplicate, zone, month mismatch
            return fail(engine, pending, f"{type(exc).__name__}: {exc}", dry_run=dry_run)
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
            return fail(engine, pending, error_summary(findings), dry_run=dry_run)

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

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process every pending PMS file.")
    parser.add_argument("--dry-run", action="store_true", help="validate only; write nothing")
    args = parser.parse_args(argv)

    engine = get_engine()
    try:
        return process(engine, dry_run=args.dry_run)
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
