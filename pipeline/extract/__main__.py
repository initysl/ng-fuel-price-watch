"""Extract every file acquire has queued and print what was found. Writes nothing.

Usage: python -m pipeline.extract
"""

import argparse
import sys

from pipeline.acquire import RawFileModifiedError, pending_files, verify_raw_file
from pipeline.db import get_engine
from pipeline.extract.excel import LayoutChangedError, extract_product_report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Inspect pending workbook extraction by product.")
    parser.add_argument("--product", choices=("PMS", "AGO", "DPK"), default="PMS")
    args = parser.parse_args(argv)
    engine = get_engine()
    try:
        pending = pending_files(engine, args.product)
    finally:
        engine.dispose()

    failed = 0
    for f in pending:
        try:
            verify_raw_file(f.path, f.sha256)  # D3: never read a file that changed
            r = extract_product_report(f.path, args.product)
        except (LayoutChangedError, RawFileModifiedError) as exc:
            failed += 1
            print(f"FAIL  {exc}")
            continue
        print(
            f"ok  {r.report_month:%Y-%m}  header row {r.header_row:>2}  "
            f"{len(r.states)} states  {len(r.zones)} zones  "
            f"national {r.national.iloc[0, -1]:,.2f}  {f.file_name}"
        )
    print(f"{len(pending) - failed}/{len(pending)} files extracted")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
