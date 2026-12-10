"""SQLAlchemy ORM entities (Single Source of Truth for metadata, logs, cache, RAG, events, exports)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Task(Base):
    """Top-level workflow task metadata and aggregated metrics."""

    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    thread_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(32))  # url | text | sample
    source_input: Mapped[str] = mapped_column(Text)
    sample_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    platforms_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    use_cache: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(
        String(32), default="PENDING", index=True
    )  # PENDING | RUNNING | WAITING_REVIEW | COMPLETED | FAILED
    current_node: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revision_round: Mapped[int] = mapped_column(Integer, default=0)
    final_state_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    total_prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_cost_cny: Mapped[float] = mapped_column(Float, default=0.0)
    saved_tokens: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    node_runs: Mapped[list[TaskNodeRun]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskNodeRun.run_seq.asc()",
    )
    events: Mapped[list[TaskEvent]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskEvent.id.asc()",
    )
    exports: Mapped[list[TaskExport]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskExport.created_at.desc()",
    )


class TaskNodeRun(Base):
    """Append-only observability log for every node execution or cache hit."""

    __tablename__ = "task_node_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    run_seq: Mapped[int] = mapped_column(Integer)
    node_name: Mapped[str] = mapped_column(String(64), index=True)
    branch_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(
        String(32), default="RUNNING"
    )  # RUNNING | COMPLETED | FAILED | STALE | SKIPPED
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_cny: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    input_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    output_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    task: Mapped[Task] = relationship(back_populates="node_runs")


class NodeCache(Base):
    """Content-addressed node output cache keyed by SHA-256 of inputs + KB version."""

    __tablename__ = "node_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    node_name: Mapped[str] = mapped_column(String(64), index=True)
    output_json: Mapped[dict] = mapped_column(JSON)
    saved_prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    saved_completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class KnowledgeDoc(Base):
    """RAG knowledge base document."""

    __tablename__ = "knowledge_docs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(
        String(64), index=True
    )  # brand_guideline | forbidden_rule | high_conv_example
    content: Mapped[str] = mapped_column(Text)
    tags_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="doc",
        cascade="all, delete-orphan",
        order_by="KnowledgeChunk.chunk_index.asc()",
    )


class KnowledgeChunk(Base):
    """Chunked knowledge text with dense vector embedding."""

    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    doc_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_docs.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[str] = mapped_column(Text)
    embedding_json: Mapped[list[float]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    doc: Mapped[KnowledgeDoc] = relationship(back_populates="chunks")


class TaskEvent(Base):
    """Persisted SSE event log supporting replay via Last-Event-ID / after_id."""

    __tablename__ = "task_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    task: Mapped[Task] = relationship(back_populates="events")


class TaskExport(Base):
    """Exported artifact metadata (.xlsx / .md)."""

    __tablename__ = "task_exports"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    format: Mapped[str] = mapped_column(String(16))  # xlsx | md
    file_path: Mapped[str] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    task: Mapped[Task] = relationship(back_populates="exports")


class AppSetting(Base):
    """Runtime-configurable application settings persisted across restarts."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
