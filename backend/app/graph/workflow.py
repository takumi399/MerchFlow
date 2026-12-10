"""Compiled LangGraph StateGraph definition for MerchFlow workflow."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.config import settings
from app.graph.nodes import WorkflowNodes
from app.graph.state import WorkflowState
from app.services.llm_router import LLMRouter


def _route_after_audit(state: WorkflowState) -> str:
    """Route back to copywrite for self-correction if audit failed within round cap."""
    passed = bool(state.get("audit_passed", True))
    audit_round = int(
        state["audit_round"]
        if state.get("audit_round") is not None
        else (state.get("revision_round") or 0)
    )
    if not passed and audit_round < settings.max_audit_rounds:
        return "copywrite"
    return "human_review"


def _route_after_human_review(state: WorkflowState) -> str:
    """Route based on HITL review decision."""
    action = str(state.get("review_action") or "approve")
    if action == "rerun_platform":
        return "copywrite"
    if action == "rerun_from_analyze_edited":
        return "copywrite"
    if action == "rerun_from_analyze":
        return "analyze"
    return "export"


def build_workflow(
    checkpointer: Any = None,
    llm_router: LLMRouter | None = None,
) -> Any:
    """Build and compile the MerchFlow LangGraph StateGraph."""
    nodes = WorkflowNodes(llm_router=llm_router)
    graph = StateGraph(WorkflowState)

    graph.add_node("ingest", nodes.ingest)
    graph.add_node("rag_retrieve", nodes.rag_retrieve)
    graph.add_node("analyze", nodes.analyze)
    graph.add_node("copywrite", nodes.copywrite)
    graph.add_node("audit", nodes.audit)
    graph.add_node("human_review", nodes.human_review)
    graph.add_node("export", nodes.export)

    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "rag_retrieve")
    graph.add_edge("rag_retrieve", "analyze")
    graph.add_edge("analyze", "copywrite")
    graph.add_edge("copywrite", "audit")

    graph.add_conditional_edges(
        "audit",
        _route_after_audit,
        {
            "copywrite": "copywrite",
            "human_review": "human_review",
        },
    )
    graph.add_conditional_edges(
        "human_review",
        _route_after_human_review,
        {
            "copywrite": "copywrite",
            "analyze": "analyze",
            "export": "export",
        },
    )
    graph.add_edge("export", END)

    return graph.compile(checkpointer=checkpointer)
