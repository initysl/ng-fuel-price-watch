"""Load: write one file's rows to core, all or nothing (Step 7).

One transaction per file. Either every fact row, the file's warnings and the log row's
``success`` are saved, or none of them are and the log row says ``failed``.
"""

from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from pipeline.acquire import verify_raw_file
from pipeline.validate import Finding


class LoadError(RuntimeError):
    """The file can't be loaded: its log row is not 'running' (or already 'success')."""


# DO UPDATE, not DO NOTHING: raw files never change (D3), so a reload carries the same values,
# and loaded_at then shows when the row was last confirmed.
_UPSERT_STATES = text(
    """
    INSERT INTO core.fact_fuel_price_state
        (product_code, state_code, price_month, report_vintage, avg_price_ngn,
         source_file_id)
    VALUES
        (:product_code, :state_code, :price_month, :report_vintage, :avg_price_ngn,
         :source_file_id)
    ON CONFLICT (product_code, state_code, price_month, report_vintage)
    DO UPDATE SET avg_price_ngn  = EXCLUDED.avg_price_ngn,
                  source_file_id = EXCLUDED.source_file_id,
                  loaded_at      = now()
    """
)

_UPSERT_AGGREGATES = text(
    """
    INSERT INTO core.fact_fuel_price_aggregate
        (product_code, level, area, price_month, report_vintage, avg_price_ngn,
         source_file_id)
    VALUES
        (:product_code, :level, :area, :price_month, :report_vintage, :avg_price_ngn,
         :source_file_id)
    ON CONFLICT (product_code, level, area, price_month, report_vintage)
    DO UPDATE SET avg_price_ngn  = EXCLUDED.avg_price_ngn,
                  source_file_id = EXCLUDED.source_file_id,
                  loaded_at      = now()
    """
)

_DELETE_ISSUES = text("DELETE FROM raw.validation_issue WHERE file_id = :file_id")

_INSERT_ISSUE = text(
    """
    INSERT INTO raw.validation_issue (file_id, rule, severity, message)
    VALUES (:file_id, :rule, :severity, :message)
    """
)

_MARK_SUCCESS = text(
    """
    UPDATE raw.ingestion_log
       SET status = 'success', rows_loaded = :rows, error_message = NULL, finished_at = now()
     WHERE file_id = :file_id AND status IN ('running', 'success')
    """
)

# Only a running attempt can fail: this never turns a loaded file into a failed one.
_MARK_FAILED = text(
    """
    UPDATE raw.ingestion_log
       SET status = 'failed', error_message = :message, finished_at = now()
     WHERE file_id = :file_id AND status = 'running'
    """
)


def mark_failed(engine: Engine, file_id: int, message: str) -> None:
    """Record a failure in its own transaction, so it survives the rollback that caused it."""
    with engine.begin() as conn:
        conn.execute(_MARK_FAILED, {"file_id": file_id, "message": message or "unknown error"})


def load_report(
    engine: Engine,
    *,
    file_id: int,
    path: Path,
    sha256: str,
    states: pd.DataFrame,
    aggregates: pd.DataFrame,
    findings: list[Finding],
) -> int:
    """Load one validated file. Returns rows_loaded (states + aggregates).

    Safe to repeat: upserts on the primary keys, warnings replaced, same counts afterwards.
    """
    # D3: refuse a file that changed after it was registered. Nothing is written, and the log
    # row stays 'running': the file has to be restored, not marked failed.
    verify_raw_file(path, sha256)

    rows = len(states) + len(aggregates)
    try:
        with engine.begin() as conn:  # commits on success, rolls back if anything escapes
            conn.execute(_UPSERT_STATES, states.to_dict(orient="records"))  # type: ignore
            conn.execute(_UPSERT_AGGREGATES, aggregates.to_dict(orient="records"))  # type: ignore

            conn.execute(_DELETE_ISSUES, {"file_id": file_id})
            if findings:  # executemany needs at least one parameter set
                conn.execute(
                    _INSERT_ISSUE,
                    [
                        {
                            "file_id": file_id,
                            "rule": f.rule,
                            "severity": f.severity,
                            "message": f.message,
                        }
                        for f in findings
                    ],
                )

            done = conn.execute(_MARK_SUCCESS, {"file_id": file_id, "rows": rows})
            if done.rowcount == 0:
                raise LoadError(f"file_id {file_id} is not running, so it can't be loaded")
    except Exception as exc:
        mark_failed(engine, file_id, f"{type(exc).__name__}: {exc}")  # second transaction
        raise
    return rows
