"""Built-in sample product endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.data.samples import BUILTIN_SAMPLES
from app.schemas.dto import SampleProductDTO

router = APIRouter(tags=["samples"])


@router.get("/samples", response_model=list[SampleProductDTO])
async def list_samples() -> list[SampleProductDTO]:
    """Return all 10 built-in demo e-commerce products."""
    return [SampleProductDTO(**item) for item in BUILTIN_SAMPLES]
