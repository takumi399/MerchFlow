"""Tests for LangGraph HITL interrupt(), partial platform rerun, STALE invalidation, and approve export."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from langgraph.types import Command
from sqlalchemy import select

import app.db.session as db_session
from app.graph.checkpointer import get_checkpointer
from app.graph.workflow import build_workflow
from app.models.entities import Task, TaskEvent, TaskExport, TaskNodeRun


@pytest.mark.asyncio
async def test_workflow_hitl_pause_partial_rerun_stale_and_approve(
    isolated_env: Path,
) -> None:
    task_id = str(uuid.uuid4())
    thread_id = f"thread-{task_id[:12]}"
    platforms = ["xiaohongshu", "taobao", "wechat"]

    async with db_session.async_session_maker() as session:
        session.add(
            Task(
                id=task_id,
                thread_id=thread_id,
                title="声境 S3 主动降噪头戴式无线耳机",
                source_type="sample",
                source_input="sample-02",
                sample_id="sample-02",
                platforms_json=platforms,
                use_cache=True,
                status="RUNNING",
            )
        )
        await session.commit()

    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {
        "task_id": task_id,
        "thread_id": thread_id,
        "source_type": "sample",
        "sample_id": "sample-02",
        "use_cache": True,
        "target_platforms": platforms,
        "all_platforms": platforms,
        "revision_round": 0,
        "run_seq": 0,
    }

    async with get_checkpointer() as checkpointer:
        workflow = build_workflow(checkpointer=checkpointer)

        # 1. Initial run pauses at WAITING_REVIEW (interrupt)
        await workflow.ainvoke(initial_state, config=config)
        snap_1 = await workflow.aget_state(config)
        assert snap_1.next == ("human_review",)
        assert snap_1.tasks and snap_1.tasks[0].interrupts

        async with db_session.async_session_maker() as session:
            task = await session.get(Task, task_id)
            assert task is not None
            assert task.status == "WAITING_REVIEW"

        taobao_before = dict(snap_1.values["copies"]["taobao"])
        wechat_before = dict(snap_1.values["copies"]["wechat"])
        xhs_before = dict(snap_1.values["copies"]["xiaohongshu"])

        # 2. rerun_platform: only xiaohongshu re-runs; taobao & wechat remain untouched
        await workflow.ainvoke(
            Command(
                resume={
                    "action": "rerun_platform",
                    "platforms": ["xiaohongshu"],
                    "feedback": "突出通勤降噪痛点",
                }
            ),
            config=config,
        )
        snap_2 = await workflow.aget_state(config)
        assert snap_2.next == ("human_review",)
        assert snap_2.values["copies"]["taobao"] == taobao_before
        assert snap_2.values["copies"]["wechat"] == wechat_before
        assert snap_2.values["copies"]["xiaohongshu"] != xhs_before
        assert "突出通勤降噪痛点" in snap_2.values["copies"]["xiaohongshu"]["body"]

        # Record prior copywrite/audit run IDs before rerun_from_analyze
        async with db_session.async_session_maker() as session:
            prior_runs = (
                (
                    await session.execute(
                        select(TaskNodeRun).where(
                            TaskNodeRun.task_id == task_id,
                            TaskNodeRun.node_name.in_(["copywrite", "audit"]),
                        )
                    )
                )
                .scalars()
                .all()
            )
            prior_ids = [r.id for r in prior_runs]
            assert len(prior_ids) >= 5

        # 3. rerun_from_analyze: marks prior copywrite/audit TaskNodeRun rows STALE
        await workflow.ainvoke(
            Command(
                resume={
                    "action": "rerun_from_analyze",
                    "feedback": "强调轻量化佩戴体验",
                }
            ),
            config=config,
        )
        snap_3 = await workflow.aget_state(config)
        assert snap_3.next == ("human_review",)
        assert any("强调轻量化佩戴体验" in sp for sp in snap_3.values["selling_points"])

        async with db_session.async_session_maker() as session:
            refreshed_prior = (
                (
                    await session.execute(
                        select(TaskNodeRun).where(TaskNodeRun.id.in_(prior_ids))
                    )
                )
                .scalars()
                .all()
            )
            assert all(r.status == "STALE" for r in refreshed_prior)

            new_completed = (
                (
                    await session.execute(
                        select(TaskNodeRun).where(
                            TaskNodeRun.task_id == task_id,
                            TaskNodeRun.id.notin_(prior_ids),
                            TaskNodeRun.node_name.in_(["analyze", "copywrite", "audit"]),
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert any(r.node_name == "analyze" and r.status == "COMPLETED" for r in new_completed)
            assert (
                sum(
                    1
                    for r in new_completed
                    if r.node_name == "copywrite" and r.status == "COMPLETED"
                )
                == 3
            )
            stale_events = (
                (
                    await session.execute(
                        select(TaskEvent).where(
                            TaskEvent.task_id == task_id,
                            TaskEvent.event_type == "node_stale",
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(stale_events) == 1

        # 4. approve: exports .xlsx & .md and marks task COMPLETED
        await workflow.ainvoke(
            Command(resume={"action": "approve"}),
            config=config,
        )
        snap_4 = await workflow.aget_state(config)
        assert snap_4.next == ()
        assert "xlsx" in snap_4.values["export_paths"]
        assert "md" in snap_4.values["export_paths"]

        async with db_session.async_session_maker() as session:
            final_task = await session.get(Task, task_id)
            assert final_task is not None
            assert final_task.status == "COMPLETED"

            exports = (
                (
                    await session.execute(
                        select(TaskExport).where(TaskExport.task_id == task_id)
                    )
                )
                .scalars()
                .all()
            )
            formats = {e.format: Path(e.file_path) for e in exports}
            assert set(formats.keys()) == {"xlsx", "md"}
            assert formats["xlsx"].is_file()
            assert formats["md"].is_file()
