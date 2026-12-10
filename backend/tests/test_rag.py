"""Tests for hybrid RAG knowledge seeding, CRUD, and retrieval."""

from __future__ import annotations

from pathlib import Path

import pytest

import app.db.session as db_session
from app.schemas.dto import KnowledgeDocCreate
from app.services.rag_service import (
    add_knowledge_doc,
    delete_knowledge_doc,
    get_kb_version,
    list_knowledge_docs,
    search_knowledge,
    seed_default_knowledge,
)


@pytest.mark.asyncio
async def test_seed_default_knowledge_is_idempotent(isolated_env: Path) -> None:
    async with db_session.async_session_maker() as session:
        docs = await list_knowledge_docs(session)
        assert len(docs) >= 10
        categories = {d.category for d in docs}
        assert {"brand_guideline", "forbidden_rule", "high_conv_example"}.issubset(
            categories
        )

        # Seeding a second time inserts 0 new docs
        inserted_again = await seed_default_knowledge(session)
        assert inserted_again == 0


@pytest.mark.asyncio
async def test_knowledge_crud_and_kb_version(isolated_env: Path) -> None:
    async with db_session.async_session_maker() as session:
        v1 = await get_kb_version(session)
        created = await add_knowledge_doc(
            session,
            KnowledgeDocCreate(
                title="2026 户外露营钛杯文案规范",
                category="brand_guideline",
                content="突出纯钛轻量化与无金属异味体验，避免使用任何夸大极限词汇。",
                tags=["露营", "钛杯", "品牌调性"],
            ),
        )
        await session.commit()

        assert created.id
        assert created.chunk_count >= 1
        assert created.title == "2026 户外露营钛杯文案规范"

        v2 = await get_kb_version(session)
        assert v2 != v1

        brand_docs = await list_knowledge_docs(session, category="brand_guideline")
        assert any(d.id == created.id for d in brand_docs)

        deleted = await delete_knowledge_doc(session, created.id)
        await session.commit()
        assert deleted is True

        assert await delete_knowledge_doc(session, created.id) is False


@pytest.mark.asyncio
async def test_search_knowledge_returns_relevant_topk(isolated_env: Path) -> None:
    async with db_session.async_session_maker() as session:
        tone_hits = await search_knowledge(
            session, query="品牌内容调性 真实克制 FABE 卖点", top_k=3
        )
        assert len(tone_hits) == 3
        assert any(h.category == "brand_guideline" for h in tone_hits)
        assert all(0.0 <= h.score <= 1.0 for h in tone_hits)

        rule_hits = await search_knowledge(
            session,
            query="广告法 禁用词 第一 全网最低 根治",
            top_k=3,
            categories=["forbidden_rule"],
        )
        assert len(rule_hits) >= 1
        assert all(h.category == "forbidden_rule" for h in rule_hits)
        assert any("广告法" in h.doc_title or "价格" in h.doc_title for h in rule_hits)

        example_hits = await search_knowledge(
            session,
            query="小红书 种草笔记 爆款标题 话题标签",
            top_k=3,
            categories=["high_conv_example"],
        )
        assert len(example_hits) >= 1
        assert all(h.category == "high_conv_example" for h in example_hits)
        assert any("小红书" in h.doc_title for h in example_hits)
