"""Runtime settings management API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.dto import (
    FetchModelsRequest,
    FetchModelsResponse,
    LLMSettingsResponse,
    TestLLMConnectionRequest,
    TestLLMConnectionResponse,
    UpdateLLMSettingsRequest,
)
from app.services.settings_service import (
    fetch_available_models,
    get_llm_settings_response,
    reset_llm_settings,
    test_llm_connection,
    update_llm_settings,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/llm", response_model=LLMSettingsResponse)
async def read_llm_settings() -> LLMSettingsResponse:
    """Return active masked LLM & workflow configuration."""
    return get_llm_settings_response()


@router.put("/llm", response_model=LLMSettingsResponse)
async def save_llm_settings(
    payload: UpdateLLMSettingsRequest,
    session: AsyncSession = Depends(get_db),
) -> LLMSettingsResponse:
    """Update LLM configuration in memory and persist overrides to the database."""
    return await update_llm_settings(session, payload)


@router.post("/llm/reset", response_model=LLMSettingsResponse)
async def reset_llm_settings_endpoint(
    session: AsyncSession = Depends(get_db),
) -> LLMSettingsResponse:
    """Restore .env/config defaults and remove persisted overrides."""
    return await reset_llm_settings(session)


@router.post("/llm/test", response_model=TestLLMConnectionResponse)
async def test_llm_connection_endpoint(
    payload: TestLLMConnectionRequest,
) -> TestLLMConnectionResponse:
    """Test connectivity against the specified OpenAI-compatible endpoint."""
    return await test_llm_connection(payload)


@router.post("/llm/models", response_model=FetchModelsResponse)
async def discover_llm_models_endpoint(
    payload: FetchModelsRequest,
) -> FetchModelsResponse:
    """Fetch available models from an OpenAI-compatible /models endpoint."""
    return await fetch_available_models(payload)
