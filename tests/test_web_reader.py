"""web_reader: reads the mart views and nothing else. Needs the test database."""

import re

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from pipeline import config
from pipeline.db import MART_VIEWS, apply_marts, set_web_reader_password

PASSWORD = config.WEB_READER_PASSWORD

@pytest.fixture
def reader(engine):
    """An engine connected as web_reader, on the test database."""
    assert engine.url.database.endswith("_test"), "refusing to change roles on a non-test database"
    apply_marts(engine)
    set_web_reader_password(engine, PASSWORD)
    reader_engine = create_engine(engine.url.set(username="web_reader", password=PASSWORD))
    yield reader_engine
    reader_engine.dispose()


def run_as_reader(reader, sql: str):
    with reader.connect() as conn:
        return conn.execute(text(sql)).fetchall()


@pytest.mark.parametrize("view", MART_VIEWS)
def test_the_reader_can_select_from_every_mart_view(reader, view):
    run_as_reader(reader, f"SELECT * FROM mart.{view} LIMIT 1")  # no permission error


@pytest.mark.parametrize(
    "table",
    ["core.dim_state", "core.fact_fuel_price_state", "raw.ingestion_log", "raw.validation_issue"],
)
def test_the_reader_cannot_read_core_or_raw(reader, table):
    with pytest.raises(DBAPIError, match="permission denied"):
        run_as_reader(reader, f"SELECT * FROM {table} LIMIT 1")


def test_the_reader_cannot_write(reader):
    with pytest.raises(DBAPIError, match="permission denied"):
        run_as_reader(reader, "DELETE FROM core.fact_fuel_price_state")
    # Refused by default_transaction_read_only before the permission check even runs.
    with pytest.raises(DBAPIError, match="permission denied|read-only transaction"):
        run_as_reader(reader, "CREATE TABLE mart.sneaky (a int)")


def test_the_reader_is_read_only_even_where_it_has_a_grant(reader):
    # It may SELECT from mart views but any write is refused outright.
    with pytest.raises(DBAPIError):
        run_as_reader(reader, "UPDATE mart.fuel_price_latest SET avg_price_ngn = 1")


def test_a_view_recreated_later_is_still_readable(engine, reader):
    with engine.begin() as conn:
        conn.execute(text("DROP VIEW mart.revisions"))  # nothing depends on it
    apply_marts(engine)  # recreates it; default privileges give the grant back

    run_as_reader(reader, "SELECT * FROM mart.revisions LIMIT 1")


def test_the_migration_has_no_password_in_it():
    sql = (config.SQL_DIR / "006_web_reader.sql").read_text(encoding="utf-8")

    assert not re.search(r"PASSWORD\s+'", sql, flags=re.IGNORECASE)

