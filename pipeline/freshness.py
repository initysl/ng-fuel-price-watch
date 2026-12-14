"""Freshness: has NBS gone quiet? Pure date logic, one query, and a small CLI.

A report for month M normally appears about RELEASE_LAG_DAYS after the end of M (the February
2026 report came out on 25 March). The next report is "overdue" once today passes that date,
and we warn when it is more than FRESHNESS_GRACE_DAYS overdue.

    uv run python -m pipeline.freshness           # check, and email if an alert is due
    uv run python -m pipeline.freshness --force   # email even if one is not due
"""

import argparse
import datetime as dt
import logging
import sys
from dataclasses import dataclass

from sqlalchemy import text

from pipeline import config
from pipeline.alerts import build_freshness_email, notify
from pipeline.db import get_engine
from pipeline.months import add_months, month_end
from pipeline.validate import WARN, Finding

log = logging.getLogger(__name__)

REPEAT_EVERY_DAYS = 7  # once overdue, remind weekly instead of on every run


@dataclass(frozen=True)
class Freshness:
    finding: Finding | None  # None means the data is fresh enough
    alert_due: bool  # whether this run should send the email


def expected_release(latest_report_month: dt.date, lag_days: int = config.RELEASE_LAG_DAYS):
    """When the report AFTER ``latest_report_month`` should appear."""
    return month_end(add_months(latest_report_month, 1)) + dt.timedelta(days=lag_days)


def check_freshness(
    latest: dt.date | None,
    today: dt.date,
    *,
    lag_days: int = config.RELEASE_LAG_DAYS,
    grace_days: int = config.FRESHNESS_GRACE_DAYS,
) -> Freshness:
    """Pure: is the newest loaded report month stale as of ``today``?"""
    if latest is None:
        return Freshness(Finding("freshness", WARN, "no reports are loaded yet"), True)

    expected = expected_release(latest, lag_days)
    overdue = (today - expected).days
    if overdue <= grace_days:
        return Freshness(None, False)

    message = (
        f"no new NBS report: {add_months(latest, 1):%b %Y} was expected around "
        f"{expected:%d %b %Y} and is {overdue} days overdue (latest loaded: {latest:%b %Y})"
    )
    # Email on the first day past the grace period, then every REPEAT_EVERY_DAYS days.
    due = (overdue - grace_days) % REPEAT_EVERY_DAYS == 1
    return Freshness(Finding("freshness", WARN, message), due)


def read_latest_report_month(engine, product: str = "PMS") -> dt.date | None:
    sql = text(
        "SELECT max(report_vintage) FROM core.fact_fuel_price_state WHERE product_code = :product"
    )
    with engine.connect() as conn:
        return conn.execute(sql, {"product": product}).scalar_one()


def run_freshness(
    engine, today: dt.date, *, product: str = "PMS", force: bool = False
) -> Freshness:
    """Check, log, and email if an alert is due. Safe to call from the flow every run."""
    check = check_freshness(read_latest_report_month(engine, product), today)
    if check.finding is not None:
        log.warning("%s", check.finding.message)
        if check.alert_due or force:
            notify(build_freshness_email(check.finding))
    return check


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Warn if NBS has gone quiet.")
    parser.add_argument("--product", choices=("PMS", "AGO", "DPK"), default="PMS")
    parser.add_argument("--force", action="store_true", help="email even if an alert isn't due")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    engine = get_engine()
    try:
        check = run_freshness(engine, dt.date.today(), product=args.product, force=args.force)
    finally:
        engine.dispose()
    print(check.finding.message if check.finding else "Fresh: no report is overdue.")
    return 0  # a stale source is a warning, not a failed job


if __name__ == "__main__":
    sys.exit(main())
