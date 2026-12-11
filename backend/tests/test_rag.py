"""Tests for hybrid RAG knowledge seeding, CRUD, and retrieval."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import update

import app.db.session as db_session
from app.models.entities import KnowledgeChunk, KnowledgeDoc
from app.schemas.dto import KnowledgeDocCreate
import app.services.rag_service as rag_service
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


@pytest.mark.asyncio
async def test_search_knowledge_rrf_rank_fusion_and_normalization(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with db_session.async_session_maker() as session:
        # Isolate RRF test corpus from seeded knowledge docs
        await session.execute(update(KnowledgeDoc).values(is_active=False))

        # 4 synthetic chunks where linear 0.60*dense + 0.40*kw would prefer chunk-dense (0.614)
        # over chunk-both (0.60), whereas true RRF (k=60) ranks chunk-both (rank 2 + rank 2)
        # strictly ahead of single-signal chunks (rank 1 + rank 4).
        specs = [
            ("doc-both", "chunk-both", "Balanced Both", 0.60, 0.60),
            ("doc-dense", "chunk-dense", "Dense Specialist", 0.99, 0.05),
            ("doc-kw", "chunk-kw", "Keyword Specialist", 0.05, 0.99),
            ("doc-weak", "chunk-weak", "Weak Baseline", 0.20, 0.20),
        ]
        for idx, (doc_id, chunk_id, title, _d, _k) in enumerate(specs):
            session.add(
                KnowledgeDoc(
                    id=doc_id,
                    title=title,
                    category="brand_guideline",
                    content=title,
                    tags_json=["rrf"],
                    is_active=True,
                )
            )
            session.add(
                KnowledgeChunk(
                    id=chunk_id,
                    doc_id=doc_id,
                    chunk_index=0,
                    category="brand_guideline",
                    content=title,
                    embedding_json=[1.0 if i == idx else 0.0 for i in range(256)],
                )
            )
        await session.commit()

        async def _fake_embed(_text: str) -> list[float]:
            return [1.0] + [0.0] * 255

        dense_by_vec = {
            tuple([1.0 if i == idx else 0.0 for i in range(256)]): d
            for idx, (_doc_id, _chunk_id, _title, d, _k) in enumerate(specs)
        }
        kw_by_title = {title: k for _doc_id, _chunk_id, title, _d, k in specs}

        monkeypatch.setattr(rag_service, "_embed_text", _fake_embed)
        monkeypatch.setattr(
            rag_service,
            "_cosine_similarity",
            lambda _q, c: dense_by_vec[tuple(c)],
        )
        monkeypatch.setattr(
            rag_service,
            "_keyword_overlap_score",
            lambda _q, _content, title, _tags: kw_by_title[title],
        )

        hits = await search_knowledge(session, query="test rrf", top_k=4)
        assert [h.chunk_id for h in hits] == [
            "chunk-both",
            "chunk-dense",
            "chunk-kw",
            "chunk-weak",
        ]
        assert all(0.0 < h.score <= 1.0 for h in hits)

        expected_scores = {
            "chunk-both": round(((1.0 / 62.0) + (1.0 / 62.0)) / (2.0 / 61.0), 4),
            "chunk-dense": round(((1.0 / 61.0) + (1.0 / 64.0)) / (2.0 / 61.0), 4),
            "chunk-kw": round(((1.0 / 64.0) + (1.0 / 61.0)) / (2.0 / 61.0), 4),
            "chunk-weak": round(((1.0 / 63.0) + (1.0 / 63.0)) / (2.0 / 61.0), 4),
        }
        for hit in hits:
            assert hit.score == expected_scores[hit.chunk_id]
        assert hits[0].dense_score == 0.6
        assert hits[0].keyword_score == 0.6


@pytest.mark.asyncio
async def test_search_knowledge_rrf_tie_break_and_top_rank_normalization(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with db_session.async_session_maker() as session:
        await session.execute(update(KnowledgeDoc).values(is_active=False))

        for doc_id, chunk_id, title in (
            ("doc-tie-b", "chunk-tie-b", "Tie B"),
            ("doc-tie-a", "chunk-tie-a", "Tie A"),
        ):
            session.add(
                KnowledgeDoc(
                    id=doc_id,
                    title=title,
                    category="brand_guideline",
                    content=title,
                    tags_json=[],
                    is_active=True,
                )
            )
            session.add(
                KnowledgeChunk(
                    id=chunk_id,
                    doc_id=doc_id,
                    chunk_index=0,
                    category="brand_guideline",
                    content=title,
                    embedding_json=[1.0] + [0.0] * 255,
                )
            )
        await session.commit()

        async def _fake_embed(_text: str) -> list[float]:
            return [1.0] + [0.0] * 255

        monkeypatch.setattr(rag_service, "_embed_text", _fake_embed)
        monkeypatch.setattr(rag_service, "_cosine_similarity", lambda _q, _c: 0.5)
        monkeypatch.setattr(
            rag_service, "_keyword_overlap_score", lambda _q, _c, _t, _tags: 0.5
        )

        hits = await search_knowledge(session, query="tie", top_k=2)
        assert [h.chunk_id for h in hits] == ["chunk-tie-a", "chunk-tie-b"]
        assert hits[0].score == 1.0
        assert hits[1].score == round((2.0 / 62.0) / (2.0 / 61.0), 4)
