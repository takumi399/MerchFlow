"""FastAPI dependency helpers."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import Request

from app.db.session import get_db


def get_workflow_or_none(request: Request) -> Any | None:
    """Return compiled LangGraph workflow stored on app.state if lifespan initialized it."""
    return getattr(request.app.state, "workflow", None)


def get_bg_tasks(request: Request) -> set[asyncio.Task[Any]]:
    """Return the background task retention set on app.state."""
    bg_tasks = getattr(request.app.state, "bg_tasks", None)
    if bg_tasks is None:
        bg_tasks = set()
        request.app.state.bg_tasks = bg_tasks
    return bg_tasks


__all__ = ["get_bg_tasks", "get_db", "get_workflow_or_none"]
