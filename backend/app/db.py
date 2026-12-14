"""Database engine and session management."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def _make_engine(url: str | None = None) -> Engine:
    settings = get_settings()
    url = url or settings.database_url
    kwargs: dict = {"future": True, "pool_pre_ping": True}
    if url.startswith("postgres") or url.startswith("postgresql"):
        # Hosted Postgres (Supabase pooler etc.): bounded pool so a
        # small instance isn't exhausted; pre-ping already set.
        kwargs.update({
            "pool_size": settings.database_pool_size,
            "max_overflow": settings.database_max_overflow,
            "pool_recycle": 300,
            # Transaction-mode poolers (Supabase Shared Pooler /
            # pgbouncer) cannot hold server-side prepared statements
            # across transactions — disable them for psycopg3.
            # connect_timeout bounds connection establishment so an
            # unreachable pooler fails fast (503) instead of hanging
            # the request on the OS TCP timeout.
            "connect_args": {
                "prepare_threshold": None,
                "connect_timeout": int(
                    getattr(settings, "database_connect_timeout", 10)),
            },
        })
    if url.startswith("sqlite"):
        # timeout=30 → sqlite3 busy timeout so concurrent writers wait
        # instead of failing instantly with "database is locked".
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    return create_engine(url, **kwargs)


def _sqlite_pragmas(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


engine = _make_engine()
if engine.url.get_backend_name() == "sqlite":
    event.listen(engine, "connect", _sqlite_pragmas)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
