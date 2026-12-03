"""Alerts by email: build the message (pure), then send it (never breaks a run).

Settings come from config, which reads them from .env:
SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, ALERT_TO and optionally ALERT_FROM.
With any of them unset, alerts are skipped with a warning and the pipeline still runs.
"""

import logging
import smtplib
import ssl
from collections.abc import Sequence
from dataclasses import dataclass
from email.message import EmailMessage

from pipeline import config
from pipeline.months import add_months
from pipeline.results import FAILED, LOADED, FileOutcome
from pipeline.validate import Finding

log = logging.getLogger(__name__)

SUBJECT_PREFIX = "[Petrol Price Watch]"
CATALOGUE_URL = "https://microdata.nigerianstat.gov.ng/index.php/catalog/157/related-materials"
RERUN = "uv run python -m pipeline.flows.monthly"


@dataclass(frozen=True)
class Email:
    subject: str
    body: str


@dataclass(frozen=True)
class EmailSettings:
    host: str
    port: int
    user: str
    password: str
    sender: str
    recipient: str


def email_settings() -> EmailSettings | None:
    """Settings from config, or None if email isn't set up."""
    if (
        config.SMTP_HOST is None
        or config.SMTP_USER is None
        or config.SMTP_PASSWORD is None
        or config.ALERT_TO is None
    ):
        return None
    return EmailSettings(
        host=config.SMTP_HOST,
        port=int(config.SMTP_PORT),
        user=config.SMTP_USER,
        password=config.SMTP_PASSWORD,
        sender=config.ALERT_FROM or config.SMTP_USER,
        recipient=config.ALERT_TO,
    )


# Building the emails


def _subject(text: str) -> str:
    # One line only: a newline in a header would be rejected (or worse, injected).
    return f"{SUBJECT_PREFIX} {' '.join(text.split())}"


def _indent(text: str, spaces: int) -> str:
    return "\n".join(" " * spaces + line for line in text.splitlines())


def _naira(value: float) -> str:
    return f"₦{value:,.2f}"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _loaded_block(outcome: FileOutcome) -> str:
    lines = [f"  {outcome.report_month:%b %Y}  {outcome.file_name}  ({outcome.rows_loaded} rows)"]
    s = outcome.summary
    if s is not None:
        change = ""
        if s.mom_pct is not None:
            change = f" ({s.mom_pct:+.1f}% vs {add_months(s.month, -1):%b %Y})"
        lines += [
            f"    National average: {_naira(s.national_avg)}{change}",
            f"    Most expensive:   {s.most_expensive[0]} {_naira(s.most_expensive[1])}",
            f"    Cheapest:         {s.cheapest[0]} {_naira(s.cheapest[1])}",
        ]
    if outcome.findings:
        lines.append(f"    {_plural(len(outcome.findings), 'warning')}:")
        lines += [_indent(f"[{f.rule}] {f.message}", 6) for f in outcome.findings]
    return "\n".join(lines)


def _failed_block(outcome: FileOutcome) -> str:
    head = f"  {outcome.file_name} ({outcome.report_month:%b %Y}). Nothing was loaded for it."
    return head + "\n" + _indent(outcome.error or "no reason recorded", 4)


def build_run_email(outcomes: Sequence[FileOutcome]) -> Email | None:
    """One email for a whole run, or None when there is nothing to say (nothing new)."""
    loaded = [o for o in outcomes if o.status == LOADED]
    failed = [o for o in outcomes if o.status == FAILED]
    if not loaded and not failed:
        return None

    warnings = sum(len(o.findings) for o in loaded)
    if failed:
        subject = f"FAILED: {failed[0].file_name}"
        if loaded:
            subject += f" ({len(loaded)} loaded before it)"
    elif len(loaded) == 1:
        subject = f"Loaded {loaded[0].report_month:%b %Y}"
        s = loaded[0].summary
        if s is not None:
            subject += f": national {_naira(s.national_avg)}"
            if s.mom_pct is not None:
                subject += f" ({s.mom_pct:+.1f}%)"
    else:
        first, last = loaded[0].report_month, loaded[-1].report_month
        subject = f"Loaded {len(loaded)} reports ({first:%b %Y} to {last:%b %Y})"
    if warnings and not failed:
        subject += f", {_plural(warnings, 'warning')}"

    parts = []
    if failed:
        parts.append("FAILED\n" + "\n".join(_failed_block(o) for o in failed))
    if loaded:
        parts.append("LOADED\n" + "\n\n".join(_loaded_block(o) for o in loaded))
    if failed:
        parts.append(
            "Fix the cause in the code or the alias seed (if a raw file was modified, restore "
            f"it), then run the flow again:\n  {RERUN}"
        )
    return Email(_subject(subject), "\n\n".join(parts) + "\n")


def build_error_email(stage: str, message: str) -> Email:
    """For a run that crashed before it could report on any file."""
    body = (
        f"The run stopped before it finished ({stage}).\n\n{_indent(message, 2)}\n\n"
        f"Check the logs, fix the cause, then run the flow again:\n  {RERUN}\n"
    )
    return Email(_subject(f"CRASHED: {stage}"), body)


def build_freshness_email(finding: Finding) -> Email:
    body = (
        f"{finding.message}\n\n"
        "This is expected if NBS has not published. Check the catalogue:\n"
        f"  {CATALOGUE_URL}\n"
    )
    return Email(_subject("WARN: no new NBS report"), body)


# Sending


def send_email(email: Email, settings: EmailSettings, *, timeout: float = 30) -> None:
    """Send one email over TLS. Raises on any failure; use notify() to swallow it."""
    message = EmailMessage()
    message["Subject"] = email.subject
    message["From"] = settings.sender
    message["To"] = settings.recipient
    message.set_content(email.body)  # UTF-8, so the naira sign survives

    context = ssl.create_default_context()
    if settings.port == 465:  # TLS from the first byte
        with smtplib.SMTP_SSL(settings.host, settings.port, context=context, timeout=timeout) as s:
            s.login(settings.user, settings.password)
            s.send_message(message)
    else:  # plain connection upgraded with STARTTLS (587)
        with smtplib.SMTP(settings.host, settings.port, timeout=timeout) as s:
            s.starttls(context=context)
            s.login(settings.user, settings.password)
            s.send_message(message)


def notify(email: Email | None) -> bool:
    """Send an alert if there is one and email is set up. Returns whether it was sent.

    Never raises: a broken alert must not fail a run that loaded its data. The failure is
    logged instead.
    """
    if email is None:
        return False
    settings = email_settings()
    if settings is None:
        log.warning("Email is not configured, so this alert was not sent: %s", email.subject)
        return False
    try:
        send_email(email, settings)
    except (smtplib.SMTPException, OSError) as exc:  # OSError covers DNS, timeouts and TLS
        log.error("Could not send alert %r: %s", email.subject, exc)
        return False
    log.info("Alert sent: %s", email.subject)
    return True
