"""Create schemas/tables, load seeds, create the mart views and the web_reader login.
Safe to run any number of times.

Usage: python -m pipeline.setup

Set WEB_READER_PASSWORD (in .env) to give the website's read-only role a login.
"""

import logging

from pipeline import config
from pipeline.db import (
    MART_VIEWS,
    apply_marts,
    get_engine,
    load_seeds,
    run_migrations,
    set_web_reader_password,
)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    engine = get_engine()
    try:
        ran = run_migrations(engine)
        counts = load_seeds(engine)
        apply_marts(engine)  # after the migrations: the views read the core tables
        has_login = bool(config.WEB_READER_PASSWORD)
        if has_login:
            set_web_reader_password(engine, config.WEB_READER_PASSWORD)  # type: ignore
    finally:
        engine.dispose()
    print(f"migrations: {', '.join(ran)}")
    for table, n in counts.items():
        print(f"{table}: {n} rows")
    print(f"marts: {', '.join(MART_VIEWS)}")
    print(
        "web_reader: login password set"
        if has_login
        else "web_reader: no login yet (set WEB_READER_PASSWORD and run setup again)"
    )


if __name__ == "__main__":
    main()
