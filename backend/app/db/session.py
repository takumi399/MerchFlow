"""Async SQLAlchemy engine and session management."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings


def _ensure_sqlite_dir(database_url: str) -> bool:
    """Ensure SQLite parent directory exists when using a file-backed DB.

    Returns True if the database is file-backed SQLite (not :memory:).
    """
    parsed = make_url(database_url)
    if not parsed.drivername.startswith("sqlite"):
        return False
    db_path = parsed.database
    if not db_path or db_path == ":memory:":
        return False
    Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    return True


def create_engine_from_url(database_url: str) -> AsyncEngine:
    """Create an AsyncEngine configured for SQLite (aiosqlite) or PostgreSQL (asyncpg)."""
    is_sqlite = database_url.startswith("sqlite")
    is_file_sqlite = _ensure_sqlite_dir(database_url) if is_sqlite else False

    kwargs: dict[str, Any] = {"echo": False}
    if not is_sqlite:
        kwargs["pool_pre_ping"] = True

    eng = create_async_engine(database_url, **kwargs)

    if is_sqlite:

        @event.listens_for(eng.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            if is_file_sqlite:
                cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.close()

    return eng


engine: AsyncEngine = create_engine_from_url(settings.database_url)
async_session_maker: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine, expire_on_commit=False, class_=AsyncSession
)


def configure_db(database_url: str) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Reconfigure module-level engine and sessionmaker (useful for tests/eval scripts)."""
    global engine, async_session_maker
    engine = create_engine_from_url(database_url)
    async_session_maker = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    return engine, async_session_maker


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async SQLAlchemy session."""
    async with async_session_maker() as session:
        yield session
