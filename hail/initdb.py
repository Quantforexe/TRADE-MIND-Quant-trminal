"""Create the HAIL schema on the configured database and seed the administrator.

    python -m hail.initdb

Use this to prepare a fresh PostgreSQL database such as a Neon branch before
starting the service. Reads settings from the environment / project `.env`
(`HAIL_DATABASE_URL`). Safe to re-run: only missing tables are created.
Production validation is skipped so the schema can be prepared before TLS and
service settings are finalised. The connection string is printed with its
password redacted; no secrets are logged.
"""

from __future__ import annotations

import re
import sys

from sqlalchemy import inspect

from .config import Settings
from .db import init_db, make_engine, make_session_factory


def redact(url: str) -> str:
    return re.sub(r"://([^:/@]+):([^@]+)@", r"://\1:***@", url)


def main() -> int:
    settings = Settings.from_env(validate=False)
    if settings.database_url.startswith("sqlite"):
        print("note: SQLite database configured; production requires PostgreSQL", file=sys.stderr)
    engine = make_engine(settings.database_url)
    try:
        before = set(inspect(engine).get_table_names())
        init_db(engine)
        after = set(inspect(engine).get_table_names())
    except Exception as exc:  # noqa: BLE001 - report and exit, never print the URL
        print(f"could not connect: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr)
        return 1
    from .api.app import seed_admin

    seed_admin(make_session_factory(engine), settings)
    created = sorted(after - before)
    print(f"database: {redact(settings.database_url)}")
    print(f"tables present: {len(after)}; created now: {len(created)}"
          + (f" ({', '.join(created)})" if created else ""))
    print(f"administrator '{settings.admin_username}': "
          + ("password configured" if settings.admin_password else "NOT created — set HAIL_ADMIN_PASSWORD"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
