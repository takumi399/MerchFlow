"""Content-addressed node output cache service."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import NodeCache, utcnow


def compute_cache_key(
    node_name: str,
    payload: Any,
    kb_version: str,
    prompt_version: str = "v1",
) -> tuple[str, str]:
    """Compute SHA-256 `(cache_key, input_hash)` for a workflow node invocation."""
    canonical_payload = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, default=str
    )
    input_hash = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()
    composite = json.dumps(
        {
            "node_name": node_name,
            "input_hash": input_hash,
            "kb_version": kb_version,
            "prompt_version": prompt_version,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    cache_key = hashlib.sha256(composite.encode("utf-8")).hexdigest()
    return cache_key, input_hash


async def get_cached_output(
    session: AsyncSession, cache_key: str
) -> NodeCache | None:
    """Retrieve cached output for `cache_key` and atomically increment hit count."""
    upd = (
        update(NodeCache)
        .where(NodeCache.cache_key == cache_key)
        .values(
            hit_count=NodeCache.hit_count + 1,
            updated_at=utcnow(),
        )
    )
    res = await session.execute(upd)
    if (res.rowcount or 0) == 0:
        return None
    await session.flush()
    stmt = (
        select(NodeCache)
        .where(NodeCache.cache_key == cache_key)
        .execution_options(populate_existing=True)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def save_cached_output(
    session: AsyncSession,
    cache_key: str,
    node_name: str,
    output_json: dict[str, Any],
    saved_prompt_tokens: int = 0,
    saved_completion_tokens: int = 0,
) -> NodeCache:
    """Atomically insert or update a cached node output record."""
    now = utcnow()
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "sqlite"

    values = {
        "cache_key": cache_key,
        "node_name": node_name,
        "output_json": output_json,
        "saved_prompt_tokens": saved_prompt_tokens,
        "saved_completion_tokens": saved_completion_tokens,
        "hit_count": 0,
        "created_at": now,
        "updated_at": now,
    }
    update_values = {
        "node_name": node_name,
        "output_json": output_json,
        "saved_prompt_tokens": saved_prompt_tokens,
        "saved_completion_tokens": saved_completion_tokens,
        "updated_at": now,
    }

    if dialect_name == "postgresql":
        stmt = (
            pg_insert(NodeCache)
            .values(**values)
            .on_conflict_do_update(
                index_elements=[NodeCache.cache_key],
                set_=update_values,
            )
        )
        await session.execute(stmt)
    elif dialect_name == "sqlite":
        stmt = (
            sqlite_insert(NodeCache)
            .values(**values)
            .on_conflict_do_update(
                index_elements=[NodeCache.cache_key],
                set_=update_values,
            )
        )
        await session.execute(stmt)
    else:
        existing = (
            await session.execute(
                select(NodeCache).where(NodeCache.cache_key == cache_key)
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(NodeCache(**values))
        else:
            for k, v in update_values.items():
                setattr(existing, k, v)

    await session.flush()
    return (
        await session.execute(
            select(NodeCache)
            .where(NodeCache.cache_key == cache_key)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
