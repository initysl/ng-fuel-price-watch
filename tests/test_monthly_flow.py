"""The monthly flow: what it does and what it emails, with the real work stubbed out.

No database, no network, no real email. Prefect itself runs for real, against its temporary
test server, so these tests are slower than the others (a few seconds to start it).
"""

import datetime as dt
from types import SimpleNamespace

import pytest
from prefect.testing.utilities import prefect_test_harness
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


@pytest.fixture(scope="module", autouse=True)
def prefect_harness():
    """Run flows against a temporary Prefect backend. Scoped to this module only."""
    with prefect_test_harness():
        yield


@pytest.fixture
def emails(monkeypatch):
    """Stub everything outside the flow. Returns the list of emails the flow tried to send."""
    sent = []
    monkeypatch.setattr(monthly, "_acquire", lambda: "registered 1 file")
    monkeypatch.setattr(monthly, "get_engine", lambda: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr(monthly, "run_freshness", lambda engine, today: None)
    monkeypatch.setattr(monthly, "notify", sent.append)
    return sent


def stub_process(monkeypatch, result=None, error=None):
    def fake(engine, dry_run):
        if error is not None:
            raise error
        return result

    monkeypatch.setattr(monthly, "process", fake)


def loaded(findings=()):
    summary = ReportSummary(MAY, 1596.25, 1532.93, ("Edo", 1722.91), ("Adamawa", 1469.83))
    return FileOutcome(
        "Fuel_MAY_2026.xlsx", MAY, LOADED, 120, findings=tuple(findings), summary=summary
    )


def failed():
    return FileOutcome("Fuel_JUNE_2026.xlsx", JUN, FAILED, error="UnknownStateError: 'Atlantis'")


# The outcomes


def test_nothing_new_is_a_quiet_success(monkeypatch, emails):
    stub_process(monkeypatch, RunResult(()))

    result = monthly_flow()

    assert result.outcomes == ()
    assert emails == []  # no news, no email


def test_a_load_emails_the_summary(monkeypatch, emails):
    stub_process(monkeypatch, RunResult((loaded(),)))

    monthly_flow()

    [email] = emails
    assert email.subject.startswith("[Petrol Price Watch] Loaded May 2026")
    assert "Edo" in email.body


def test_a_load_with_warnings_says_so(monkeypatch, emails):
    warn = Finding("zone_mean", WARN, "1 zone average(s) differ")
    stub_process(monkeypatch, RunResult((loaded([warn]),)))

    monthly_flow()

    [email] = emails
    assert "1 warning" in email.subject
    assert "zone_mean" in email.body


def test_a_failed_file_emails_once_and_fails_the_run(monkeypatch, emails):
    stub_process(monkeypatch, RunResult((failed(),)))

    with pytest.raises(PipelineFailed, match="Fuel_JUNE_2026.xlsx"):
        monthly_flow()

    [email] = emails  # exactly one alert, with the file and the reason
    assert email.subject.startswith("[Petrol Price Watch] FAILED: Fuel_JUNE_2026.xlsx")
    assert "'Atlantis'" in email.body


def test_a_crash_emails_and_fails_the_run(monkeypatch, emails):
    stub_process(monkeypatch, error=RuntimeError("boom"))

    with pytest.raises(RuntimeError, match="boom"):
        monthly_flow()

    [email] = emails
    assert "CRASHED" in email.subject
    assert "boom" in email.body


def test_an_acquire_failure_emails_and_fails_the_run(monkeypatch, emails):
    def broken():
        raise AcquireError("pipeline.acquire exited with code 1:\nRawFileModifiedError: x.xlsx")

    monkeypatch.setattr(monthly, "_acquire", broken)
    stub_process(monkeypatch, RunResult(()))

    with pytest.raises(AcquireError):
        monthly_flow()

    [email] = emails
    assert "acquire failed" in email.subject
    assert "RawFileModifiedError" in email.body


def test_the_freshness_check_runs_even_when_a_file_failed(monkeypatch, emails):
    calls = []
    monkeypatch.setattr(monthly, "run_freshness", lambda engine, today: calls.append(today))
    stub_process(monkeypatch, RunResult((failed(),)))

    with pytest.raises(PipelineFailed):
        monthly_flow()

    assert len(calls) == 1


def test_a_broken_freshness_check_does_not_fail_the_run(monkeypatch, emails):
    def broken(engine, today):
        raise OperationalError("SELECT 1", {}, Exception("connection lost"))

    monkeypatch.setattr(monthly, "run_freshness", broken)
    stub_process(monkeypatch, RunResult(()))

    assert monthly_flow().outcomes == ()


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
