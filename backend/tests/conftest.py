"""Shared pytest fixtures providing isolated SQLite DB, checkpointer, and mock LLM mode."""

from __future__ import annotations

from pathlib import Path
from typing import AsyncIterator

import pytest
import pytest_asyncio

import app.db.session as db_session
from app.config import settings
from app.db.init_db import init_db
from app.events.event_bus import event_bus
from app.services.settings_service import MANAGED_LLM_FIELDS


@pytest_asyncio.fixture
async def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Path]:
    """Configure an isolated SQLite DB, checkpointer DB, export dir, and force_mock_llm=True."""
    db_file = tmp_path / "test_merchflow.db"
    cp_file = tmp_path / "test_checkpoints.db"
    export_dir = tmp_path / "exports"
    upload_dir = tmp_path / "uploads"
    export_dir.mkdir(parents=True, exist_ok=True)
    upload_dir.mkdir(parents=True, exist_ok=True)

    for field in MANAGED_LLM_FIELDS:
        monkeypatch.setattr(settings, field, getattr(settings, field))

    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{db_file}")
    monkeypatch.setattr(settings, "checkpointer_db_path", str(cp_file))
    monkeypatch.setattr(settings, "export_dir", str(export_dir))
    monkeypatch.setattr(settings, "upload_dir", str(upload_dir))
    monkeypatch.setattr(settings, "force_mock_llm", True)
    monkeypatch.setattr(settings, "embedding_api_key", "")

    event_bus._subscribers.clear()
    engine, maker = db_session.configure_db(settings.database_url)
    await init_db(target_engine=engine, target_session_maker=maker)

    try:
        yield tmp_path
    finally:
        event_bus._subscribers.clear()
        await engine.dispose()
