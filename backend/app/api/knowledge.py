"""RAG knowledge base management and search endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.dto import (
    KnowledgeCategory,
    KnowledgeChunkMatchDTO,
    KnowledgeDocCreate,
    KnowledgeDocDTO,
    KnowledgeSearchRequest,
)
from app.services.rag_service import (
    add_knowledge_doc,
    delete_knowledge_doc,
    list_knowledge_docs,
    search_knowledge,
)

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("", response_model=list[KnowledgeDocDTO])
async def list_knowledge(
    category: KnowledgeCategory | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[KnowledgeDocDTO]:
    """List active knowledge base documents, optionally filtered by category."""
    return await list_knowledge_docs(session, category=category)


@router.post("", response_model=KnowledgeDocDTO, status_code=status.HTTP_201_CREATED)
async def create_knowledge(
    payload: KnowledgeDocCreate,
    session: AsyncSession = Depends(get_db),
) -> KnowledgeDocDTO:
    """Create a knowledge document, chunk it, and compute embeddings."""
    doc = await add_knowledge_doc(session, payload)
    await session.commit()
    return doc


@router.delete("/{doc_id}")
async def remove_knowledge(
    doc_id: str,
    session: AsyncSession = Depends(get_db),
) -> dict[str, str | bool]:
    """Delete a knowledge document and its chunks."""
    deleted = await delete_knowledge_doc(session, doc_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge document {doc_id} not found",
        )
    await session.commit()
    return {"deleted": True, "id": doc_id}


@router.post("/search", response_model=list[KnowledgeChunkMatchDTO])
async def search_knowledge_endpoint(
    payload: KnowledgeSearchRequest,
    session: AsyncSession = Depends(get_db),
) -> list[KnowledgeChunkMatchDTO]:
    """Run hybrid dense + keyword RAG retrieval against the knowledge base."""
    return await search_knowledge(
        session,
        query=payload.query,
        top_k=payload.top_k,
        categories=payload.categories,
    )
