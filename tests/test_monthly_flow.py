"""The monthly flow: what it does and what it emails, with the real work stubbed out.

No database, no network, no real email. Prefect itself runs for real, against its temporary
test server, so these tests are slower than the others (a few seconds to start it).
"""

import datetime as dt
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import OperationalError

from pipeline.flows import monthly
from pipeline.flows.monthly import AcquireError, PipelineFailed, monthly_flow
from pipeline.results import (
    FAILED,
    LOADED,
    FileOutcome,
    ReportSummary,
    RunResult,
)
from pipeline.validate import WARN, Finding

MAY, JUN = dt.date(2026, 5, 1), dt.date(2026, 6, 1)
ORIGINAL_FRESHNESS_TASK = monthly.freshness_task


@pytest.fixture
def emails(monkeypatch):
    """Stub task boundaries and I/O; exercise the flow function without a Prefect server."""
    sent = []
    monkeypatch.setattr(monthly, "get_run_logger", lambda: SimpleNamespace(info=lambda *a: None))
    monkeypatch.setattr(monthly, "freshness_task", lambda product="PMS": None)
    monkeypatch.setattr(monthly, "notify", sent.append)
    return sent


def stub_ingest(monkeypatch, result=None, error=None):
    def fake(product="PMS"):
        if error is not None:
            raise error
        return result

    monkeypatch.setattr(monthly, "ingest_task", fake)


def loaded(findings=()):
    summary = ReportSummary(MAY, 1596.25, 1532.93, ("Edo", 1722.91), ("Adamawa", 1469.83))
    return FileOutcome(
        "Fuel_MAY_2026.xlsx", MAY, LOADED, 120, findings=tuple(findings), summary=summary
    )


def failed():
    return FileOutcome("Fuel_JUNE_2026.xlsx", JUN, FAILED, error="UnknownStateError: 'Atlantis'")


# The outcomes


def test_nothing_new_is_a_quiet_success(monkeypatch, emails):
    stub_ingest(monkeypatch, RunResult(()))

    result = monthly_flow.fn()

    assert result.outcomes == ()
    assert emails == []  # no news, no email


def test_a_load_emails_the_summary(monkeypatch, emails):
    stub_ingest(monkeypatch, RunResult((loaded(),)))

    monthly_flow.fn()

    [email] = emails
    assert email.subject.startswith("[Petrol Price Watch] Loaded May 2026")
    assert "Edo" in email.body


def test_a_load_with_warnings_says_so(monkeypatch, emails):
    warn = Finding("zone_mean", WARN, "1 zone average(s) differ")
    stub_ingest(monkeypatch, RunResult((loaded([warn]),)))

    monthly_flow.fn()

    [email] = emails
    assert "1 warning" in email.subject
    assert "zone_mean" in email.body


def test_a_failed_file_emails_once_and_fails_the_run(monkeypatch, emails):
    stub_ingest(monkeypatch, RunResult((failed(),)))

    with pytest.raises(PipelineFailed, match="Fuel_JUNE_2026.xlsx"):
        monthly_flow.fn()

    [email] = emails  # exactly one alert, with the file and the reason
    assert email.subject.startswith("[Petrol Price Watch] FAILED: Fuel_JUNE_2026.xlsx")
    assert "'Atlantis'" in email.body


def test_a_crash_emails_and_fails_the_run(monkeypatch, emails):
    stub_ingest(monkeypatch, error=RuntimeError("boom"))

    with pytest.raises(RuntimeError, match="boom"):
        monthly_flow.fn()

    [email] = emails
    assert "CRASHED" in email.subject
    assert "boom" in email.body


def test_an_acquire_failure_emails_and_fails_the_run(monkeypatch, emails):
    stub_ingest(
        monkeypatch,
        error=AcquireError("pipeline.acquire exited with code 1:\nRawFileModifiedError: x.xlsx"),
    )

    with pytest.raises(AcquireError):
        monthly_flow.fn()

    [email] = emails
    assert "acquire failed" in email.subject
    assert "RawFileModifiedError" in email.body


def test_the_freshness_check_runs_even_when_a_file_failed(monkeypatch, emails):
    calls = []
    monkeypatch.setattr(monthly, "freshness_task", lambda product="PMS": calls.append(product))
    stub_ingest(monkeypatch, RunResult((failed(),)))

    with pytest.raises(PipelineFailed):
        monthly_flow.fn()

    assert len(calls) == 1


def test_a_broken_freshness_check_does_not_fail_the_run(monkeypatch, emails):
    def broken(engine, today):
        raise OperationalError("SELECT 1", {}, Exception("connection lost"))

    monkeypatch.setattr(monthly, "run_freshness", broken)
    monkeypatch.setattr(monthly, "get_engine", lambda: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr(
        monthly, "get_run_logger", lambda: SimpleNamespace(exception=lambda *args: None)
    )

    ORIGINAL_FRESHNESS_TASK.fn()


# What gets retried


class StateWith:
    """The bit of a Prefect state that retry_condition_fn looks at."""

    def __init__(self, error):
        self.error = error

    def result(self):
        raise self.error


def test_only_a_dropped_database_connection_is_retried():
    dropped = OperationalError("SELECT 1", {}, Exception("server closed the connection"))

    assert monthly._transient(None, None, StateWith(dropped)) is True
    assert monthly._transient(None, None, StateWith(ValueError("layout changed"))) is False
    assert monthly._transient(None, None, StateWith(AcquireError("bad"))) is False
    assert monthly._transient(None, None, StateWith(RuntimeError("bug"))) is False
