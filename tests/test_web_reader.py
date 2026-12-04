"""web_reader: reads the mart views and nothing else. Needs the test database.

Roles belong to the whole Postgres server, not to one database. So these tests never change the
real web_reader's password (that would break the dev site on the same server). Permissions are
checked with SET ROLE, and the password function is tested on a throwaway role.
"""

import re

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from pipeline import config
from pipeline.db import MART_VIEWS, apply_marts, set_web_reader_password


@pytest.fixture(autouse=True)
def marts(engine):
    assert engine.url.database.endswith("_test"), "refusing to run against a non-test database"
    apply_marts(engine)


def as_reader(engine, sql: str):
    """Run one statement as web_reader. SET LOCAL ROLE ends with the transaction."""
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL ROLE web_reader"))
        return conn.execute(text(sql)).fetchall()


@pytest.mark.parametrize("view", MART_VIEWS)
def test_the_reader_can_select_from_every_mart_view(engine, view):
    as_reader(engine, f"SELECT * FROM mart.{view} LIMIT 1")  # no permission error


@pytest.mark.parametrize(
    "table",
    ["core.dim_state", "core.fact_fuel_price_state", "raw.ingestion_log", "raw.validation_issue"],
)
def test_the_reader_cannot_read_core_or_raw(engine, table):
    with pytest.raises(DBAPIError, match="permission denied"):
        as_reader(engine, f"SELECT * FROM {table} LIMIT 1")


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM core.fact_fuel_price_state",
        "TRUNCATE core.fact_fuel_price_state",
        "INSERT INTO core.dim_product VALUES ('XXX', 'x', 'x')",
        "CREATE TABLE mart.sneaky (a int)",
    ],
)
def test_the_reader_cannot_write(engine, statement):
    with pytest.raises(DBAPIError, match="permission denied"):
        as_reader(engine, statement)


def test_a_view_recreated_later_is_still_readable(engine):
    with engine.begin() as conn:
        conn.execute(text("DROP VIEW mart.revisions"))  # nothing depends on it
    apply_marts(engine)  # recreates it; default privileges give the grant back

    as_reader(engine, "SELECT * FROM mart.revisions LIMIT 1")


def test_the_role_is_read_only_and_limited_by_default(engine):
    # ALTER ROLE ... SET applies when the role logs in, so SET ROLE can't show it: read the catalog.
    with engine.connect() as conn:
        config_, limit = conn.execute(
            text("SELECT rolconfig, rolconnlimit FROM pg_roles WHERE rolname = 'web_reader'")
        ).one()

    assert "default_transaction_read_only=on" in config_
    assert "statement_timeout=15s" in config_
    assert limit == 20


def test_the_migration_has_no_password_in_it():
    sql = (config.SQL_DIR / "006_web_reader.sql").read_text(encoding="utf-8")

    assert not re.search(r"PASSWORD\s+'", sql, flags=re.IGNORECASE)


# set_web_reader_password, on a throwaway role so the real web_reader is left alone


@pytest.fixture
def throwaway_role(engine):
    role = "web_reader_pw_test"
    with engine.begin() as conn:
        conn.execute(text(f"DROP ROLE IF EXISTS {role}"))
        conn.execute(text(f"CREATE ROLE {role} NOLOGIN"))
    yield role
    with engine.begin() as conn:
        conn.execute(text(f"DROP ROLE IF EXISTS {role}"))


def test_the_password_function_gives_a_role_a_working_login(engine, throwaway_role):
    password = 'it\'s a "tricky" password; 123'  # quotes and a semicolon must survive

    set_web_reader_password(engine, password, role=throwaway_role)

    login = create_engine(engine.url.set(username=throwaway_role, password=password))
    try:
        with login.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        login.dispose()


def test_a_short_password_is_refused(engine):
    with pytest.raises(ValueError, match="at least 12"):
        set_web_reader_password(engine, "short")
