"""Root API v1 router and health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import knowledge, metrics, samples, settings as settings_api, tasks, uploads
from app.api.deps import get_db
from app.config import settings

api_router = APIRouter(prefix="/api/v1")


@api_router.get("/health", tags=["health"])
async def health_check(session: AsyncSession = Depends(get_db)) -> dict[str, str | bool]:
    """Verify database connectivity and report active LLM mode."""
    await session.execute(text("SELECT 1"))
    db_kind = "postgresql" if settings.database_url.startswith("postgresql") else "sqlite"
    has_real_key = bool(
        settings.primary_llm_api_key.strip() or settings.fallback_llm_api_key.strip()
    )
    mock_llm = settings.force_mock_llm or not has_real_key
    return {
        "status": "ok",
        "db": db_kind,
        "mock_llm": mock_llm,
        "primary_provider": settings.primary_llm_provider,
        "primary_model": settings.primary_llm_model,
        "primary_fast_model": settings.primary_fast_model,
        "primary_vision_model": settings.primary_vision_model,
    }


api_router.include_router(samples.router)
api_router.include_router(tasks.router)
api_router.include_router(knowledge.router)
api_router.include_router(metrics.router)
api_router.include_router(uploads.router)
api_router.include_router(settings_api.router)
