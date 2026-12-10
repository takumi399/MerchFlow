"""Task lifecycle, SSE streaming, HITL review resume, and artifact export endpoints."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Literal
from urllib.parse import urlparse

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.responses import FileResponse
from langgraph.types import Command
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sse_starlette.sse import EventSourceResponse

import app.db.session as db_session
from app.api.deps import get_bg_tasks, get_db, get_workflow_or_none
from app.data.samples import get_sample_by_id
from app.events.event_bus import emit_task_event, event_bus, serialize_task_event
from app.graph.checkpointer import get_checkpointer
from app.graph.workflow import build_workflow
from app.models.entities import Task, TaskEvent, TaskExport, utcnow
from app.schemas.dto import (
    CreateTaskRequest,
    ReviewRequest,
    ReviewResponse,
    TaskCreatedResponse,
    TaskDetailResponse,
    TaskEventDTO,
    TaskExportDTO,
    TaskMetricsDTO,
    TaskNodeRunDTO,
    TaskSummaryResponse,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _serialize_summary(task: Task) -> TaskSummaryResponse:
    return TaskSummaryResponse(
        id=task.id,
        thread_id=task.thread_id,
        title=task.title,
        source_type=task.source_type,
        sample_id=task.sample_id,
        platforms=list(task.platforms_json or []),
        use_cache=task.use_cache,
        status=task.status,
        current_node=task.current_node,
        revision_round=task.revision_round,
        total_prompt_tokens=task.total_prompt_tokens,
        total_completion_tokens=task.total_completion_tokens,
        total_cost_cny=task.total_cost_cny,
        saved_tokens=task.saved_tokens,
        error_message=task.error_message,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _serialize_detail(
    task: Task, live_state: dict[str, Any] | None = None
) -> TaskDetailResponse:
    node_runs = [TaskNodeRunDTO.model_validate(r) for r in task.node_runs]
    active_runs = [r for r in task.node_runs if r.status != "STALE"]
    exports = [TaskExportDTO.model_validate(e) for e in task.exports]
    total_prompt = int(task.total_prompt_tokens or 0)
    total_completion = int(task.total_completion_tokens or 0)
    metrics = TaskMetricsDTO(
        total_prompt_tokens=total_prompt,
        total_completion_tokens=total_completion,
        total_tokens=total_prompt + total_completion,
        total_cost_cny=float(task.total_cost_cny or 0.0),
        saved_tokens=int(task.saved_tokens or 0),
        cache_hits=sum(1 for r in active_runs if r.cache_hit),
        node_count=len(active_runs),
        total_latency_ms=sum(int(r.latency_ms or 0) for r in active_runs),
        revision_round=int(task.revision_round or 0),
    )
    return TaskDetailResponse(
        **_serialize_summary(task).model_dump(),
        source_input=task.source_input,
        state=live_state or task.final_state_json,
        node_runs=node_runs,
        exports=exports,
        metrics=metrics,
    )


async def _invoke_with_workflow(
    app: Any,
    payload: Any,
    thread_id: str,
) -> None:
    """Invoke the compiled workflow using app.state.workflow or a fallback checkpointer."""
    config = {"configurable": {"thread_id": thread_id}}
    workflow = getattr(app.state, "workflow", None)
    if workflow is not None:
        await workflow.ainvoke(payload, config=config)
        return
    async with get_checkpointer() as checkpointer:
        compiled = build_workflow(checkpointer=checkpointer)
        await compiled.ainvoke(payload, config=config)


async def _mark_task_failed_if_needed(task_id: str, exc: Exception) -> None:
    async with db_session.async_session_maker() as session:
        task = await session.get(Task, task_id)
        if task is None or task.status == "FAILED":
            return
        task.status = "FAILED"
        task.error_message = str(exc)
        task.updated_at = utcnow()
        await emit_task_event(
            session,
            task_id,
            "task_failed",
            {
                "task_id": task_id,
                "node_name": task.current_node,
                "error": str(exc),
            },
        )


async def _run_initial_workflow(
    app: Any,
    task_id: str,
    thread_id: str,
    initial_state: dict[str, Any],
) -> None:
    try:
        async with db_session.async_session_maker() as session:
            task = await session.get(Task, task_id)
            if task is not None:
                task.status = "RUNNING"
                task.updated_at = utcnow()
            await emit_task_event(
                session,
                task_id,
                "task_started",
                {
                    "task_id": task_id,
                    "thread_id": thread_id,
                    "platforms": initial_state.get("all_platforms", []),
                },
            )
        await _invoke_with_workflow(app, initial_state, thread_id)
    except Exception as exc:
        await _mark_task_failed_if_needed(task_id, exc)


async def _run_resume_workflow(
    app: Any,
    task_id: str,
    thread_id: str,
    resume_payload: dict[str, Any],
) -> None:
    try:
        await _invoke_with_workflow(app, Command(resume=resume_payload), thread_id)
    except Exception as exc:
        await _mark_task_failed_if_needed(task_id, exc)


@router.post("", response_model=TaskCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: CreateTaskRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
    bg_tasks: set[asyncio.Task[Any]] = Depends(get_bg_tasks),
) -> TaskCreatedResponse:
    """Create a new workflow task and start execution asynchronously."""
    sample = None
    if payload.source_type == "sample":
        sample = get_sample_by_id(payload.sample_id or "")
        if sample is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown sample_id: {payload.sample_id}",
            )

    task_id = str(uuid.uuid4())
    thread_id = f"thread-{task_id[:12]}"
    if payload.source_type == "sample":
        source_input = str(payload.sample_id)
        default_title = str(sample["title"]) if sample else "示例商品任务"
    elif payload.source_type == "url":
        source_input = str(payload.source_url).strip()
        parsed_host = (urlparse(source_input).hostname or "").strip()
        default_title = (
            f"网页抓取 · {parsed_host}"[:120] if parsed_host else "网页抓取任务"
        )
    elif payload.source_type == "image":
        source_input = ",".join(payload.image_urls)
        note = (payload.raw_text or "").strip()
        default_title = note.splitlines()[0].strip()[:80] if note else "商品识图爆款任务"
    else:
        source_input = str(payload.raw_text).strip()
        first_line = source_input.splitlines()[0].strip()[:80] if source_input else ""
        default_title = first_line or "文本分析任务"

    title = (payload.title or "").strip() or default_title
    platforms = list(payload.platforms)

    task = Task(
        id=task_id,
        thread_id=thread_id,
        title=title[:255],
        source_type=payload.source_type,
        source_input=source_input,
        sample_id=payload.sample_id,
        platforms_json=platforms,
        use_cache=payload.use_cache,
        status="PENDING",
    )
    session.add(task)
    await session.commit()

    initial_state: dict[str, Any] = {
        "task_id": task_id,
        "thread_id": thread_id,
        "source_type": payload.source_type,
        "source_url": payload.source_url,
        "raw_text": payload.raw_text,
        "sample_id": payload.sample_id,
        "image_urls": list(payload.image_urls),
        "viral_style": payload.viral_style,
        "use_cache": payload.use_cache,
        "target_platforms": platforms,
        "all_platforms": platforms,
        "revision_round": 0,
        "audit_round": 0,
        "run_seq": 0,
    }

    bg = asyncio.create_task(
        _run_initial_workflow(request.app, task_id, thread_id, initial_state)
    )
    bg_tasks.add(bg)
    bg.add_done_callback(bg_tasks.discard)

    return TaskCreatedResponse(task_id=task_id, thread_id=thread_id, status="PENDING")


@router.get("", response_model=list[TaskSummaryResponse])
async def list_tasks(
    session: AsyncSession = Depends(get_db),
) -> list[TaskSummaryResponse]:
    """List all tasks ordered by creation time descending."""
    stmt = select(Task).order_by(Task.created_at.desc())
    tasks = (await session.execute(stmt)).scalars().all()
    return [_serialize_summary(t) for t in tasks]


@router.get("/{task_id}", response_model=TaskDetailResponse)
async def get_task_detail(
    task_id: str,
    session: AsyncSession = Depends(get_db),
    workflow: Any | None = Depends(get_workflow_or_none),
) -> TaskDetailResponse:
    """Return full task detail including node_runs, workflow state, exports, and metrics."""
    stmt = (
        select(Task)
        .options(selectinload(Task.node_runs), selectinload(Task.exports))
        .where(Task.id == task_id)
    )
    task = (await session.execute(stmt)).scalar_one_or_none()
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    live_state: dict[str, Any] | None = task.final_state_json
    if workflow is not None:
        try:
            snap = await workflow.aget_state({"configurable": {"thread_id": task.thread_id}})
            if snap and isinstance(snap.values, dict) and snap.values:
                live_state = {**(task.final_state_json or {}), **dict(snap.values)}
        except Exception:
            pass

    return _serialize_detail(task, live_state=live_state)


@router.get("/{task_id}/events", response_model=list[TaskEventDTO])
async def list_task_events(
    task_id: str,
    after_id: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> list[TaskEventDTO]:
    """Return persisted SSE events for a task (used to inspect archived/completed tasks)."""
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )
    stmt = (
        select(TaskEvent)
        .where(TaskEvent.task_id == task_id, TaskEvent.id > after_id)
        .order_by(TaskEvent.id.asc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        TaskEventDTO(
            id=row.id,
            event_type=row.event_type,
            payload=dict(row.payload_json or {}),
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/{task_id}/stream")
async def stream_task_events(
    task_id: str,
    request: Request,
    after_id: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    session: AsyncSession = Depends(get_db),
) -> EventSourceResponse:
    """Stream persisted replay events (id > after_id) followed by live EventBus SSE events."""
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    header_cursor = (
        int(last_event_id) if (last_event_id and last_event_id.strip().isdigit()) else 0
    )
    cursor = max(after_id, header_cursor)

    async def event_generator() -> AsyncIterator[dict[str, str]]:
        sent_ids: set[int] = set()
        terminal_seen = False

        async with event_bus.subscription(task_id) as queue:
            async with db_session.async_session_maker() as replay_session:
                stmt = (
                    select(TaskEvent)
                    .where(TaskEvent.task_id == task_id, TaskEvent.id > cursor)
                    .order_by(TaskEvent.id.asc())
                )
                replay_rows = (await replay_session.execute(stmt)).scalars().all()
                current_task = await replay_session.get(Task, task_id)
                current_status = current_task.status if current_task else task.status

            for row in replay_rows:
                evt = serialize_task_event(row)
                sent_ids.add(evt["id"])
                if evt["event_type"] in {"task_completed", "task_failed"}:
                    terminal_seen = True
                yield {
                    "id": str(evt["id"]),
                    "event": evt["event_type"],
                    "data": json.dumps(evt, ensure_ascii=False),
                }

            if terminal_seen or current_status in {"COMPLETED", "FAILED"}:
                return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
                    continue

                evt_id = int(evt.get("id") or 0)
                if evt_id and evt_id in sent_ids:
                    continue
                if evt_id:
                    sent_ids.add(evt_id)

                yield {
                    "id": str(evt_id) if evt_id else "",
                    "event": str(evt.get("event_type") or "message"),
                    "data": json.dumps(evt, ensure_ascii=False),
                }
                if evt.get("event_type") in {"task_completed", "task_failed"}:
                    break

    return EventSourceResponse(event_generator(), ping=15)


@router.post("/{task_id}/review", response_model=ReviewResponse)
async def submit_task_review(
    task_id: str,
    payload: ReviewRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
    bg_tasks: set[asyncio.Task[Any]] = Depends(get_bg_tasks),
) -> ReviewResponse:
    """Resume a paused WAITING_REVIEW task with human review decision."""
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )
    thread_id = task.thread_id
    stmt = (
        update(Task)
        .where(Task.id == task_id, Task.status == "WAITING_REVIEW")
        .values(status="RUNNING", updated_at=utcnow())
    )
    res = await session.execute(stmt)
    await session.commit()
    if res.rowcount != 1:
        await session.refresh(task)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Task is in status {task.status}, expected WAITING_REVIEW",
        )

    resume_payload: dict[str, Any] = {
        "action": payload.action,
        "feedback": payload.feedback,
        "platforms": list(payload.platforms) if payload.platforms else None,
        "edited_copies": payload.edited_copies,
        "edited_analysis": payload.edited_analysis,
    }

    bg = asyncio.create_task(
        _run_resume_workflow(request.app, task_id, thread_id, resume_payload)
    )
    bg_tasks.add(bg)
    bg.add_done_callback(bg_tasks.discard)

    return ReviewResponse(
        task_id=task_id,
        status="RUNNING",
        action=payload.action,
        message="Review submitted, resuming workflow",
    )


@router.get("/{task_id}/export")
async def export_task_file(
    task_id: str,
    format: Literal["xlsx", "md"] = Query(default="xlsx"),
    session: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Download exported .xlsx or .md deliverable for a completed task."""
    stmt = (
        select(TaskExport)
        .where(TaskExport.task_id == task_id, TaskExport.format == format)
        .order_by(TaskExport.created_at.desc())
    )
    export_row = (await session.execute(stmt)).scalars().first()
    if export_row is None or not Path(export_row.file_path).is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Export ({format}) not available for task {task_id}",
        )

    media_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if format == "xlsx"
        else "text/markdown; charset=utf-8"
    )
    return FileResponse(
        path=export_row.file_path,
        media_type=media_type,
        filename=f"merchflow_{task_id}.{format}",
    )
