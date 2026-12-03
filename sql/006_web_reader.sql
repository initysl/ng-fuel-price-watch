-- Step 11: a read-only role for the website. It can read the mart views and nothing else.
-- There is deliberately no login password in this file, because a password in a SQL file ends
-- up in git. pipeline.setup sets it from the WEB_READER_PASSWORD environment variable
-- (db.set_web_reader_password). Every statement is re-runnable.

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'web_reader') THEN
        CREATE ROLE web_reader NOLOGIN;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA mart TO web_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO web_reader;

-- Views created later get the grant too. apply_marts recreates the views after the
-- migrations run, and dropping a view removes its grants.
ALTER DEFAULT PRIVILEGES IN SCHEMA mart GRANT SELECT ON TABLES TO web_reader;

-- No access to raw or core. A view runs with its owner's rights, so the mart views still work
-- for this role even though it cannot read the tables underneath them.
REVOKE ALL ON SCHEMA raw, core FROM web_reader;

-- Defence in depth: even if a grant were added by mistake, this role cannot write,
-- cannot run a query for long, and cannot hold many connections.
ALTER ROLE web_reader SET default_transaction_read_only = on;
ALTER ROLE web_reader SET statement_timeout = '15s';
ALTER ROLE web_reader CONNECTION LIMIT 20;