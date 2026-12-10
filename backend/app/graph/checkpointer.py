"""LangGraph async checkpointer factory supporting SQLite and PostgreSQL."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from app.config import settings


def _normalize_postgres_dsn(database_url: str) -> str:
    """Convert SQLAlchemy asyncpg DSN to standard psycopg PostgreSQL DSN."""
    if database_url.startswith("postgresql+asyncpg://"):
        return "postgresql://" + database_url[len("postgresql+asyncpg://") :]
    if database_url.startswith("postgresql+psycopg://"):
        return "postgresql://" + database_url[len("postgresql+psycopg://") :]
    return database_url


@asynccontextmanager
async def get_checkpointer() -> AsyncIterator[Any]:
    """Yield an initialized AsyncPostgresSaver or AsyncSqliteSaver based on settings."""
    if settings.database_url.startswith("postgresql"):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        dsn = _normalize_postgres_dsn(settings.database_url)
        async with AsyncPostgresSaver.from_conn_string(dsn) as checkpointer:
            await checkpointer.setup()
            yield checkpointer
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        db_path = Path(settings.checkpointer_db_path).expanduser()
        if str(db_path) != ":memory:":
            db_path.resolve().parent.mkdir(parents=True, exist_ok=True)
        async with AsyncSqliteSaver.from_conn_string(str(db_path)) as checkpointer:
            await checkpointer.conn.execute("PRAGMA busy_timeout=5000;")
            await checkpointer.setup()
            yield checkpointer
