"""Platform-wide observability and token savings metrics endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.entities import Task, TaskNodeRun
from app.schemas.dto import MetricsSummaryResponse

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/summary", response_model=MetricsSummaryResponse)
async def get_metrics_summary(
    session: AsyncSession = Depends(get_db),
) -> MetricsSummaryResponse:
    """Return aggregated task counts, token consumption, cache savings, and audit rounds."""
    tasks = (await session.execute(select(Task))).scalars().all()
    runs = (await session.execute(select(TaskNodeRun))).scalars().all()
    active_runs = [r for r in runs if r.status != "STALE"]

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.status == "COMPLETED")
    waiting_review_tasks = sum(1 for t in tasks if t.status == "WAITING_REVIEW")
    failed_tasks = sum(1 for t in tasks if t.status == "FAILED")

    total_prompt = sum(int(t.total_prompt_tokens or 0) for t in tasks)
    total_completion = sum(int(t.total_completion_tokens or 0) for t in tasks)
    total_tokens = total_prompt + total_completion
    total_cost = round(sum(float(t.total_cost_cny or 0.0) for t in tasks), 6)
    total_saved = sum(int(t.saved_tokens or 0) for t in tasks)

    cache_eligible = sum(1 for r in active_runs if r.node_name in {"analyze", "copywrite"})
    cache_hits = sum(1 for r in active_runs if r.cache_hit)
    cache_hit_rate = (
        round(cache_hits / cache_eligible, 4) if cache_eligible > 0 else 0.0
    )
    avg_audit_rounds = (
        round(sum(int(t.revision_round or 0) for t in tasks) / total_tasks, 2)
        if total_tasks > 0
        else 0.0
    )

    return MetricsSummaryResponse(
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        waiting_review_tasks=waiting_review_tasks,
        failed_tasks=failed_tasks,
        total_prompt_tokens=total_prompt,
        total_completion_tokens=total_completion,
        total_tokens=total_tokens,
        total_cost_cny=total_cost,
        total_saved_tokens=total_saved,
        cache_hit_count=cache_hits,
        cache_eligible_runs=cache_eligible,
        cache_hit_rate=cache_hit_rate,
        avg_audit_rounds=avg_audit_rounds,
    )
