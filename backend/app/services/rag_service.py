"""Hybrid RAG knowledge service (dense vector cosine + character n-gram overlap via RRF)."""

from __future__ import annotations

import hashlib
import math
import re
import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.data.seed_knowledge import DEFAULT_KNOWLEDGE_DOCS
from app.models.entities import KnowledgeChunk, KnowledgeDoc
from app.schemas.dto import (
    KnowledgeChunkMatchDTO,
    KnowledgeDocCreate,
    KnowledgeDocDTO,
)

_EMBED_DIM = 256
_RRF_K = 60
_RRF_MAX_RAW = 2.0 / (_RRF_K + 1)


def _normalize_vector(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return vec
    return [v / norm for v in vec]


def _local_embed(text: str, dim: int = _EMBED_DIM) -> list[float]:
    """Deterministic local 256-dim embedding using char n-grams and word tokens."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    vec = [0.0] * dim
    if not cleaned:
        return vec

    features: list[tuple[str, float]] = []
    # Character unigrams, bigrams, and trigrams work well for Chinese + English mix
    compact = cleaned.replace(" ", "")
    for n, weight in ((1, 1.0), (2, 1.6), (3, 2.0)):
        if len(compact) >= n:
            for i in range(len(compact) - n + 1):
                features.append((f"{n}:{compact[i : i + n]}", weight))

    for tok in re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]{2,}", cleaned):
        features.append((f"w:{tok}", 2.2))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    return _normalize_vector(vec)


async def _embed_text(text: str) -> list[float]:
    """Compute embedding via configured API or deterministic local fallback."""
    if settings.embedding_api_key.strip():
        try:
            url = settings.embedding_base_url.rstrip("/") + "/embeddings"
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {settings.embedding_api_key}"},
                    json={"model": settings.embedding_model, "input": text[:2000]},
                )
                resp.raise_for_status()
                data = resp.json()
                emb = data["data"][0]["embedding"]
                if isinstance(emb, list) and emb:
                    return _normalize_vector([float(x) for x in emb])
        except Exception:
            pass
    return _local_embed(text)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def _extract_ngrams(text: str) -> set[str]:
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", "", (text or "").lower())
    grams: set[str] = set()
    for ch in cleaned:
        grams.add(ch)
    for n in (2, 3):
        for i in range(max(0, len(cleaned) - n + 1)):
            grams.add(cleaned[i : i + n])
    for tok in re.findall(r"[a-z0-9_]{2,}", (text or "").lower()):
        grams.add(tok)
    return grams


def _keyword_overlap_score(query: str, content: str, title: str, tags: list[str]) -> float:
    q_grams = _extract_ngrams(query)
    if not q_grams:
        return 0.0
    doc_text = f"{title} {' '.join(tags)} {content}"
    d_grams = _extract_ngrams(doc_text)
    if not d_grams:
        return 0.0
    overlap = len(q_grams & d_grams)
    base_score = overlap / max(1, min(len(q_grams), 24))
    tag_boost = 0.0
    q_lower = query.lower()
    for tag in tags:
        if tag.lower() in q_lower:
            tag_boost += 0.15
    return min(1.0, base_score + min(0.3, tag_boost))


def _chunk_text(content: str, max_chars: int = 420) -> list[str]:
    paragraphs = [p.strip() for p in content.splitlines() if p.strip()]
    if not paragraphs:
        return [content.strip()] if content.strip() else []

    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 1 <= max_chars:
            buf = f"{buf}\n{para}".strip()
        else:
            if buf:
                chunks.append(buf)
            if len(para) <= max_chars:
                buf = para
            else:
                for i in range(0, len(para), max_chars):
                    chunks.append(para[i : i + max_chars])
                buf = ""
    if buf:
        chunks.append(buf)
    return chunks


async def get_kb_version(session: AsyncSession) -> str:
    """Return a deterministic content hash representing the active knowledge base state."""
    stmt = (
        select(KnowledgeDoc.id, KnowledgeDoc.title, KnowledgeDoc.category, KnowledgeDoc.content)
        .where(KnowledgeDoc.is_active.is_(True))
        .order_by(KnowledgeDoc.id.asc())
    )
    rows = (await session.execute(stmt)).all()
    h = hashlib.sha256()
    for doc_id, title, category, content in rows:
        h.update(f"{doc_id}|{category}|{title}|{content}\n".encode("utf-8"))
    return h.hexdigest()[:16]


async def add_knowledge_doc(
    session: AsyncSession, payload: KnowledgeDocCreate
) -> KnowledgeDocDTO:
    """Insert a knowledge doc and its embedded chunks."""
    doc = KnowledgeDoc(
        id=str(uuid.uuid4()),
        title=payload.title.strip(),
        category=payload.category,
        content=payload.content.strip(),
        tags_json=list(dict.fromkeys(t.strip() for t in payload.tags if t.strip())),
        is_active=True,
    )
    session.add(doc)
    await session.flush()

    chunks_text = _chunk_text(doc.content)
    for idx, text_piece in enumerate(chunks_text):
        embed_input = f"{doc.title}\n{' '.join(doc.tags_json)}\n{text_piece}"
        emb = await _embed_text(embed_input)
        chunk = KnowledgeChunk(
            id=str(uuid.uuid4()),
            doc_id=doc.id,
            chunk_index=idx,
            category=doc.category,
            content=text_piece,
            embedding_json=emb,
        )
        session.add(chunk)

    await session.flush()
    return KnowledgeDocDTO(
        id=doc.id,
        title=doc.title,
        category=doc.category,
        content=doc.content,
        tags=list(doc.tags_json),
        is_active=doc.is_active,
        chunk_count=len(chunks_text),
        created_at=doc.created_at,
    )


async def seed_default_knowledge(session: AsyncSession) -> int:
    """Idempotently seed default brand guidelines, forbidden rules, and templates."""
    existing_titles = set(
        (await session.execute(select(KnowledgeDoc.title))).scalars().all()
    )
    inserted = 0
    for item in DEFAULT_KNOWLEDGE_DOCS:
        if item["title"] in existing_titles:
            continue
        await add_knowledge_doc(
            session,
            KnowledgeDocCreate(
                title=item["title"],
                category=item["category"],
                content=item["content"],
                tags=item.get("tags", []),
            ),
        )
        inserted += 1
    return inserted


async def list_knowledge_docs(
    session: AsyncSession, category: str | None = None
) -> list[KnowledgeDocDTO]:
    """List active knowledge documents with chunk counts."""
    stmt = select(KnowledgeDoc).where(KnowledgeDoc.is_active.is_(True))
    if category:
        stmt = stmt.where(KnowledgeDoc.category == category)
    stmt = stmt.order_by(KnowledgeDoc.created_at.desc())
    docs = (await session.execute(stmt)).scalars().all()

    results: list[KnowledgeDocDTO] = []
    for doc in docs:
        chunk_ids = (
            await session.execute(
                select(KnowledgeChunk.id).where(KnowledgeChunk.doc_id == doc.id)
            )
        ).scalars().all()
        results.append(
            KnowledgeDocDTO(
                id=doc.id,
                title=doc.title,
                category=doc.category,
                content=doc.content,
                tags=list(doc.tags_json or []),
                is_active=doc.is_active,
                chunk_count=len(chunk_ids),
                created_at=doc.created_at,
            )
        )
    return results


async def delete_knowledge_doc(session: AsyncSession, doc_id: str) -> bool:
    """Delete a knowledge document (and cascade-delete its chunks)."""
    doc = await session.get(KnowledgeDoc, doc_id)
    if doc is None:
        return False
    await session.delete(doc)
    await session.flush()
    return True


async def search_knowledge(
    session: AsyncSession,
    query: str,
    top_k: int = 5,
    categories: list[str] | None = None,
) -> list[KnowledgeChunkMatchDTO]:
    """Hybrid search combining dense cosine similarity and character n-gram overlap via RRF (k=60)."""
    stmt = (
        select(KnowledgeChunk, KnowledgeDoc)
        .join(KnowledgeDoc, KnowledgeChunk.doc_id == KnowledgeDoc.id)
        .where(KnowledgeDoc.is_active.is_(True))
    )
    if categories:
        stmt = stmt.where(KnowledgeChunk.category.in_(categories))

    rows = (await session.execute(stmt)).all()
    if not rows:
        return []

    query_vec = await _embed_text(query)
    candidates: list[tuple[KnowledgeChunk, KnowledgeDoc, float, float, list[str]]] = []
    for chunk, doc in rows:
        chunk_vec = list(chunk.embedding_json or [])
        if len(chunk_vec) != len(query_vec):
            chunk_vec = _local_embed(f"{doc.title}\n{chunk.content}")
            q_local = _local_embed(query)
            dense = _cosine_similarity(q_local, chunk_vec)
        else:
            dense = _cosine_similarity(query_vec, chunk_vec)

        tags = list(doc.tags_json or [])
        kw = _keyword_overlap_score(query, chunk.content, doc.title, tags)
        candidates.append((chunk, doc, dense, kw, tags))

    dense_ranked = sorted(candidates, key=lambda item: (-item[2], item[0].id))
    kw_ranked = sorted(candidates, key=lambda item: (-item[3], item[0].id))
    dense_ranks = {item[0].id: rank for rank, item in enumerate(dense_ranked, start=1)}
    kw_ranks = {item[0].id: rank for rank, item in enumerate(kw_ranked, start=1)}

    scored: list[KnowledgeChunkMatchDTO] = []
    for chunk, doc, dense, kw, tags in candidates:
        rank_dense = dense_ranks[chunk.id]
        rank_kw = kw_ranks[chunk.id]
        raw_rrf = 1.0 / (_RRF_K + rank_dense) + 1.0 / (_RRF_K + rank_kw)
        hybrid = round(min(1.0, raw_rrf / _RRF_MAX_RAW), 4)
        scored.append(
            KnowledgeChunkMatchDTO(
                chunk_id=chunk.id,
                doc_id=doc.id,
                doc_title=doc.title,
                category=chunk.category,
                content=chunk.content,
                score=hybrid,
                dense_score=round(dense, 4),
                keyword_score=round(kw, 4),
                tags=tags,
            )
        )

    scored.sort(key=lambda item: (-item.score, item.chunk_id))
    return scored[:top_k]
