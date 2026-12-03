"""Freshness and month arithmetic: pure date logic, no database."""

import datetime as dt

import pytest

from pipeline.freshness import check_freshness, expected_release
from pipeline.months import add_months, month_end

JAN, MAY = dt.date(2026, 1, 1), dt.date(2026, 5, 1)
LAG, GRACE = 25, 45  # passed explicitly, so these tests don't depend on config


def fresh(latest, today):
    return check_freshness(latest, today, lag_days=LAG, grace_days=GRACE)


# Month arithmetic


@pytest.mark.parametrize(
    ("month", "n", "expected"),
    [
        (dt.date(2026, 5, 1), 1, dt.date(2026, 6, 1)),
        (dt.date(2026, 12, 1), 1, dt.date(2027, 1, 1)),  # across a year end
        (dt.date(2026, 1, 1), -1, dt.date(2025, 12, 1)),
        (dt.date(2026, 5, 1), -12, dt.date(2025, 5, 1)),
        (dt.date(2026, 5, 1), 0, dt.date(2026, 5, 1)),
    ],
)
def test_add_months(month, n, expected):
    assert add_months(month, n) == expected


@pytest.mark.parametrize(
    ("month", "expected"),
    [
        (dt.date(2026, 2, 1), dt.date(2026, 2, 28)),
        (dt.date(2028, 2, 1), dt.date(2028, 2, 29)),  # leap year
        (dt.date(2026, 6, 15), dt.date(2026, 6, 30)),  # any day of the month works
        (dt.date(2026, 12, 1), dt.date(2026, 12, 31)),
    ],
)
def test_month_end(month, expected):
    assert month_end(month) == expected


# When is the next report due?


def test_expected_release_matches_a_real_release():
    # The February 2026 report came out on 25 March 2026, so with January as the latest
    # loaded month, February's report is expected on 25 March.
    assert expected_release(JAN, LAG) == dt.date(2026, 3, 25)


def test_expected_release_after_may_is_late_july():
    assert expected_release(MAY, LAG) == dt.date(2026, 7, 25)  # June ends on the 30th


# Is the data stale?

DUE = dt.date(2026, 7, 25)  # expected release of the June report, when May is the latest


def test_not_stale_on_the_expected_day_or_before():
    assert fresh(MAY, DUE).finding is None
    assert fresh(MAY, dt.date(2026, 6, 1)).finding is None


def test_not_stale_exactly_at_the_end_of_the_grace_period():
    result = fresh(MAY, DUE + dt.timedelta(days=GRACE))

    assert result.finding is None
    assert result.alert_due is False


def test_stale_one_day_after_the_grace_period():
    result = fresh(MAY, DUE + dt.timedelta(days=GRACE + 1))

    assert result.finding is not None
    assert result.finding.rule == "freshness"
    assert result.finding.severity == "WARN"
    assert "Jun 2026" in result.finding.message  # the report that is missing
    assert "46 days overdue" in result.finding.message
    assert "latest loaded: May 2026" in result.finding.message


def test_the_alert_is_sent_on_the_first_day_then_weekly():
    def due(days_past_grace):
        return fresh(MAY, DUE + dt.timedelta(days=GRACE + days_past_grace)).alert_due

    assert due(1) is True  # first day past the grace period
    assert [due(d) for d in range(2, 8)] == [False] * 6
    assert due(8) is True  # a week later
    assert due(9) is False
    assert due(15) is True


def test_nothing_loaded_yet_is_a_warning_that_alerts():
    result = fresh(None, dt.date(2026, 11, 22))

    assert result.finding is not None
    assert "no reports are loaded" in result.finding.message
    assert result.alert_due is True


def test_the_real_situation_today_is_stale():
    # NBS has published nothing since May 2026, so on this date it must warn.
    assert fresh(MAY, dt.date(2026, 11, 22)).finding is not None
