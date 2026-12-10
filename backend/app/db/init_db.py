"""Database initialization and idempotent knowledge seeding."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.db.base import Base
import app.db.session as db_session
import app.models.entities  # noqa: F401  Ensure all ORM models are registered on Base.metadata


async def init_db(
    target_engine: AsyncEngine | None = None,
    target_session_maker: async_sessionmaker[AsyncSession] | None = None,
) -> None:
    """Create tables (and pgvector extension on PostgreSQL) and seed default knowledge."""
    eng = target_engine or db_session.engine
    maker = target_session_maker or db_session.async_session_maker

    async with eng.begin() as conn:
        if conn.dialect.name == "postgresql":
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)

    from app.services.rag_service import seed_default_knowledge
    from app.services.settings_service import load_persisted_settings

    async with maker() as session:
        await seed_default_knowledge(session)
        await load_persisted_settings(session)
        await session.commit()
