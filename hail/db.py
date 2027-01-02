"""Database engine/session helpers. PostgreSQL in production (Neon), SQLite
for development and tests — the same ORM models run on both."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def make_engine(url: str, *, pool_size: int = 5, max_overflow: int = 5):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    # PostgreSQL. Cloud databases such as Neon sit behind TLS and (usually) a
    # transaction-mode connection pooler, which does not support session-level
    # prepared statements: prepare_threshold=0 keeps psycopg compatible with it.
    parsed = make_url(url)
    connect_args = {"connect_timeout": 10, "prepare_threshold": 0}
    if "sslmode" not in parsed.query:
        connect_args["sslmode"] = "require"
    return create_engine(url, pool_pre_ping=True, pool_size=pool_size, max_overflow=max_overflow,
                         connect_args=connect_args)


def make_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


def init_db(engine) -> None:
    """Create missing tables. Additive and idempotent: existing tables and
    data are never altered or dropped. Schema changes to existing tables
    require an explicit migration (see docs/DEPLOYMENT.md)."""
    import hail.models  # noqa: F401  (register mappings)

    Base.metadata.create_all(engine)
