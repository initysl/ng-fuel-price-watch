"""Prefect flow: acquire -> process -> alert. One command takes a release to the marts.

    uv run python -m pipeline.flows.monthly

- Nothing new is a normal, quiet success: no email.
- A bad file fails the run, emails you the reason, and is never retried. Retrying can't fix a
  layout change or an unknown state name, it only delays the alert.
- Only a dropped database connection is retried. Retrying is safe because every step is
  idempotent, and acquire opens a fresh attempt for a file that was marked failed (D23), which
  is why acquire and process are retried together.
- An alert that can't be sent is logged, never raised: the data is already loaded.
"""

import argparse
import datetime as dt
import subprocess
import sys

from prefect import flow, get_run_logger, task
from sqlalchemy.exc import OperationalError

from pipeline.alerts import build_error_email, build_run_email, notify
from pipeline.db import get_engine
from pipeline.freshness import run_freshness
from pipeline.results import RunResult
from pipeline.run import process

ACQUIRE_TIMEOUT_SECONDS = 600


class AcquireError(RuntimeError):
    """``python -m pipeline.acquire`` failed or timed out."""


class PipelineFailed(RuntimeError):
    """At least one file failed. Raised last, so the flow run is marked Failed."""


def _acquire(product: str = "PMS") -> str:
    """Register newly dropped files by running the existing acquire command.

    A subprocess keeps this flow independent of acquire's internals: the command line is the
    interface. Swap it for a direct function call if acquire exposes one.
    """
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pipeline.acquire", "--product", product],
            capture_output=True,
            text=True,
            timeout=ACQUIRE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise AcquireError(
            f"pipeline.acquire did not finish in {ACQUIRE_TIMEOUT_SECONDS}s"
        ) from exc
    output = (proc.stdout + proc.stderr).strip()
    if proc.returncode != 0:
        raise AcquireError(f"pipeline.acquire exited with code {proc.returncode}:\n{output}")
    return output


def _transient(task, task_run, state) -> bool:  # Prefect's signature for retry_condition_fn
    """Retry only when the database connection dropped. A bad file can't be fixed by retrying."""
    try:
        state.result()
    except OperationalError:
        return True
    except Exception:
        return False
    return False


@task(retries=2, retry_delay_seconds=[5, 30], retry_condition_fn=_transient, log_prints=True)
def ingest_task(product: str = "PMS") -> RunResult:
    logger = get_run_logger()
    acquire_output = _acquire() if product == "PMS" else _acquire(product)
    logger.info("acquire output:\n%s", acquire_output or "(none)")
    engine = get_engine()
    try:
        if product == "PMS":
            return process(engine, dry_run=False)
        return process(engine, dry_run=False, product=product)
    finally:
        engine.dispose()


@task
def freshness_task(product: str = "PMS") -> None:
    """Warn if NBS has gone quiet. A failure here is logged, never allowed to fail the run."""
    logger = get_run_logger()
    try:
        engine = get_engine()
        try:
            if product == "PMS":
                run_freshness(engine, dt.date.today())
            else:
                run_freshness(engine, dt.date.today(), product=product)
        finally:
            engine.dispose()
    except Exception:
        logger.exception("Freshness check failed")


@flow(name="fuel-monthly", log_prints=True)
def monthly_flow(product: str = "PMS") -> RunResult:
    logger = get_run_logger()
    try:
        result = ingest_task(product)
    except Exception as exc:  # anything that stopped the run before it could report on files
        stage = "acquire failed" if isinstance(exc, AcquireError) else "unexpected error"
        notify(build_error_email(stage, f"{type(exc).__name__}: {exc}"))
        raise

    if result.outcomes:
        notify(build_run_email(result.outcomes))
    else:
        logger.info("Nothing new.")

    freshness_task(product)

    if not result.ok:
        names = ", ".join(o.file_name for o in result.failed)
        raise PipelineFailed(f"failed: {names}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Acquire and ingest monthly NBS price reports.")
    parser.add_argument("--product", choices=("PMS", "AGO", "DPK"), default="PMS")
    args = parser.parse_args()
    try:
        monthly_flow(args.product)
    except Exception:  # already logged by Prefect and emailed above
        sys.exit(1)
