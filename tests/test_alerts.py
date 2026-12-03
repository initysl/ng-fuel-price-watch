"""Alerts: the emails and how they are sent. No network, no database."""

import datetime as dt
import logging
import smtplib

import pandas as pd
import pytest

from pipeline import alerts, config
from pipeline.alerts import (
    Email,
    EmailSettings,
    build_error_email,
    build_freshness_email,
    build_run_email,
    email_settings,
    notify,
    send_email,
)
from pipeline.results import (
    FAILED,
    LOADED,
    FileOutcome,
    ReportSummary,
    summarise_report,
)
from pipeline.validate import WARN, Finding

APR, MAY, JUN = dt.date(2026, 4, 1), dt.date(2026, 5, 1), dt.date(2026, 6, 1)
SETTINGS = EmailSettings("smtp.test", 587, "me@test", "pw", "me@test", "you@test")


def a_summary() -> ReportSummary:
    return ReportSummary(
        month=MAY,
        national_avg=1596.25,
        previous_avg=1532.93,  # +4.1%
        most_expensive=("Edo", 1722.91),
        cheapest=("Adamawa", 1469.83),
    )


def loaded(findings=(), month=MAY, name="Fuel_MAY_2026.xlsx") -> FileOutcome:
    return FileOutcome(
        name, month, LOADED, rows_loaded=120, findings=tuple(findings), summary=a_summary()
    )


def failed(error="UnknownStateError: 1 state label(s) not in state_alias:\n  'Atlantis'"):
    return FileOutcome("Fuel_JUNE_2026.xlsx", JUN, FAILED, error=error)


# summarise_report


def test_summarise_report_headline_numbers():
    states = pd.DataFrame(
        {
            "state_code": ["NG-LA", "NG-ED", "NG-AD"] * 2,
            "price_month": [APR] * 3 + [MAY] * 3,
            "avg_price_ngn": [1000.0, 1100.0, 900.0, 1100.0, 1300.0, 1000.0],
        }
    )
    names = {"NG-LA": "Lagos", "NG-ED": "Edo", "NG-AD": "Adamawa"}

    summary = summarise_report(states, MAY, names)

    assert summary.national_avg == pytest.approx(1133.3333, rel=1e-6)
    assert summary.previous_avg == pytest.approx(1000.0)
    assert summary.mom_pct == pytest.approx(13.3333, rel=1e-4)
    assert summary.most_expensive == ("Edo", 1300.0)
    assert summary.cheapest == ("Adamawa", 1000.0)


def test_summarise_report_without_a_previous_month():
    states = pd.DataFrame(
        {"state_code": ["NG-LA", "NG-ED"], "price_month": [MAY] * 2, "avg_price_ngn": [1.0, 2.0]}
    )

    summary = summarise_report(states, MAY, {})  # no names: falls back to the code

    assert summary.previous_avg is None
    assert summary.mom_pct is None
    assert summary.most_expensive == ("NG-ED", 2.0)


# build_run_email


def test_nothing_new_sends_nothing():
    assert build_run_email([]) is None


def test_a_clean_load_says_the_headline_in_the_subject():
    email = build_run_email([loaded()])

    assert email is not None
    assert email.subject == "[Petrol Price Watch] Loaded May 2026: national ₦1,596.25 (+4.1%)"
    assert "National average: ₦1,596.25 (+4.1% vs Apr 2026)" in email.body
    assert "Most expensive:   Edo ₦1,722.91" in email.body
    assert "Cheapest:         Adamawa ₦1,469.83" in email.body
    assert "(120 rows)" in email.body


def test_warnings_appear_in_the_subject_and_the_body():
    warn = Finding("zone_mean", WARN, "1 zone average(s) differ\n  North Central: 1,287.90")

    email = build_run_email([loaded([warn])])

    assert email is not None
    assert email.subject.endswith(", 1 warning")
    assert "[zone_mean] 1 zone average(s) differ" in email.body
    assert "North Central: 1,287.90" in email.body  # the multi-line message is kept


def test_several_loaded_files_make_one_email():
    email = build_run_email([loaded(month=APR, name="a.xlsx"), loaded(month=MAY, name="b.xlsx")])

    assert email is not None
    assert email.subject == "[Petrol Price Watch] Loaded 2 reports (Apr 2026 to May 2026)"
    assert "a.xlsx" in email.body
    assert "b.xlsx" in email.body


def test_a_failed_file_puts_the_file_and_the_reason_first():
    email = build_run_email([failed()])

    assert email is not None
    assert email.subject == "[Petrol Price Watch] FAILED: Fuel_JUNE_2026.xlsx"
    assert "'Atlantis'" in email.body
    assert "Nothing was loaded for it" in email.body
    assert "uv run python -m pipeline.flows.monthly" in email.body
    assert "LOADED" not in email.body


def test_a_failure_after_some_loads_says_so():
    email = build_run_email([loaded(), failed()])

    assert email is not None
    assert email.subject.endswith("FAILED: Fuel_JUNE_2026.xlsx (1 loaded before it)")
    assert "LOADED" in email.body
    assert email.body.index("FAILED") < email.body.index("LOADED")


def test_a_subject_is_always_one_line():
    messy = FileOutcome("bad\nname.xlsx", JUN, FAILED, error="x")
    email = build_run_email([messy])

    assert email is not None
    assert "\n" not in email.subject


def test_error_and_freshness_emails():
    crash = build_error_email("unexpected error", "RuntimeError: boom")
    stale = build_freshness_email(Finding("freshness", WARN, "no new NBS report: Jun 2026"))

    assert crash.subject == "[Petrol Price Watch] CRASHED: unexpected error"
    assert "RuntimeError: boom" in crash.body
    assert stale.subject == "[Petrol Price Watch] WARN: no new NBS report"
    assert "no new NBS report: Jun 2026" in stale.body
    assert "microdata.nigerianstat.gov.ng" in stale.body


# Settings


def set_config(monkeypatch, **values):
    base = dict(
        SMTP_HOST="smtp.test",
        SMTP_PORT=587,
        SMTP_USER="me@test",
        SMTP_PASSWORD="pw",
        ALERT_TO="you@test",
        ALERT_FROM=None,
    )
    for name, value in {**base, **values}.items():
        monkeypatch.setattr(config, name, value, raising=False)


def test_settings_come_from_config(monkeypatch):
    set_config(monkeypatch)

    assert email_settings() == SETTINGS  # sender falls back to the SMTP user


@pytest.mark.parametrize("missing", ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "ALERT_TO"])
def test_settings_are_none_if_anything_is_missing(monkeypatch, missing):
    set_config(monkeypatch, **{missing: None})

    assert email_settings() is None


# Sending


@pytest.fixture
def fake_smtp(monkeypatch):
    connections = []

    class Fake:
        uses_ssl = False

        def __init__(self, host, port, timeout=None, context=None):
            self.host, self.port = host, port
            self.tls, self.login_args, self.message = False, None, None
            connections.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self, context=None):
            self.tls = True

        def login(self, user, password):
            self.login_args = (user, password)

        def send_message(self, message):
            self.message = message

    class FakeSSL(Fake):
        uses_ssl = True

    monkeypatch.setattr(alerts.smtplib, "SMTP", Fake)
    monkeypatch.setattr(alerts.smtplib, "SMTP_SSL", FakeSSL)
    return connections


def test_send_email_uses_starttls_then_logs_in_then_sends(fake_smtp):
    send_email(Email("[x] ₦ test", "National: ₦1,596.25\n"), SETTINGS)

    [conn] = fake_smtp
    assert (conn.host, conn.port) == ("smtp.test", 587)
    assert conn.tls is True
    assert conn.login_args == ("me@test", "pw")
    assert conn.message["Subject"] == "[x] ₦ test"
    assert (conn.message["From"], conn.message["To"]) == ("me@test", "you@test")
    assert conn.message.get_content() == "National: ₦1,596.25\n"  # the naira sign survives


def test_port_465_uses_ssl_from_the_start(fake_smtp):
    send_email(Email("s", "b"), EmailSettings("smtp.test", 465, "u", "p", "u", "t"))

    [conn] = fake_smtp
    assert conn.uses_ssl is True
    assert conn.tls is False  # no STARTTLS on top of SSL


def test_notify_sends_when_configured(monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "email_settings", lambda: SETTINGS)
    monkeypatch.setattr(alerts, "send_email", lambda email, settings: sent.append(email))

    assert notify(Email("s", "b")) is True
    assert sent == [Email("s", "b")]


def test_notify_with_nothing_to_send_does_nothing():
    assert notify(None) is False


def test_notify_without_config_skips_with_a_warning(monkeypatch, caplog):
    monkeypatch.setattr(alerts, "email_settings", lambda: None)
    caplog.set_level(logging.WARNING)

    assert notify(Email("subject here", "b")) is False
    assert "not configured" in caplog.text
    assert "subject here" in caplog.text


@pytest.mark.parametrize(
    "error", [smtplib.SMTPAuthenticationError(535, b"bad password"), TimeoutError("timed out")]
)
def test_notify_never_raises_when_sending_fails(monkeypatch, caplog, error):
    def boom(email, settings):
        raise error

    monkeypatch.setattr(alerts, "email_settings", lambda: SETTINGS)
    monkeypatch.setattr(alerts, "send_email", boom)
    caplog.set_level(logging.ERROR)

    assert notify(Email("s", "b")) is False  # the run carries on
    assert "Could not send alert" in caplog.text

