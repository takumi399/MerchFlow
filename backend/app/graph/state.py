"""LangGraph workflow state schema."""

from __future__ import annotations

from typing import Any, TypedDict


class WorkflowState(TypedDict, total=False):
    """Single source of truth state persisted in LangGraph checkpointer."""

    task_id: str
    thread_id: str
    source_type: str
    source_url: str | None
    raw_text: str | None
    sample_id: str | None
    image_urls: list[str]
    viral_style: str
    use_cache: bool

    product: dict[str, Any]  # title, price, category, highlights, raw_text
    kb_version: str
    rag_citations: list[dict[str, Any]]

    selling_points: list[str]
    target_audience: str
    tone_guidance: str
    compliance_notes: list[str]

    target_platforms: list[str]
    all_platforms: list[str]
    copies: dict[str, dict[str, Any]]

    audit_passed: bool
    audit_score: int
    audit_violations: list[dict[str, Any]]
    audit_feedback: str
    revision_round: int
    audit_round: int

    review_action: str
    review_feedback: str
    export_paths: dict[str, str]
    run_seq: int
