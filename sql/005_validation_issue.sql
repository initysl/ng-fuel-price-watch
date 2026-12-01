-- Step 6/7: the findings validation raised for each file, so warnings stay queryable.
-- A new file, not an edit of an earlier one (D20). Every statement is re-runnable.
CREATE TABLE IF NOT EXISTS raw.validation_issue (
    issue_id   bigserial   PRIMARY KEY,
    file_id    bigint      NOT NULL REFERENCES raw.ingestion_log (file_id),
    rule       text        NOT NULL,
    severity   text        NOT NULL CHECK (severity IN ('WARN', 'ERROR')),
    message    text        NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_validation_issue_file ON raw.validation_issue (file_id);

COMMENT ON TABLE raw.validation_issue IS 'Validation findings per ingestion attempt. Loaded files carry WARNs only: an ERROR stops the load and is recorded in ingestion_log.error_message.';