"""Tests for compliance audit rules, LLMRouter failover, and self-correction loop."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

import app.db.session as db_session
from app.config import Settings
from app.graph.checkpointer import get_checkpointer
from app.graph.workflow import build_workflow
from app.models.entities import Task, TaskNodeRun
from app.services.audit_rules import run_rule_audit
from app.services.llm_router import LLMRouter


def _valid_copies() -> dict[str, dict]:
    return {
        "xiaohongshu": {
            "title": "真实使用一周｜换季保湿精华体验分享",
            "body": "最近换季皮肤容易干燥，试了这款五重玻尿酸精华液。" * 4,
            "tags": ["#美妆护肤", "#真实测评", "#保湿精华"],
            "citations_used": ["品效工坊品牌内容调性与真实性准则"],
        },
        "taobao": {
            "title": "透润修护玻尿酸精华液 30ml 通勤补水保湿",
            "selling_points": ["五重玻尿酸复配", "2%泛醇B5舒缓", "无酒精配方"],
            "body": "透明成分参数与温和肤感说明，适合日常早晚护肤。",
            "tags": ["美妆护肤", "官方规格"],
            "citations_used": ["全渠道视觉节奏与卖点分层表达规范"],
        },
        "wechat": {
            "title": "理性种草｜换季保湿精华到底看哪些核心参数？",
            "body": "一、护肤痛点\n二、成分拆解\n三、使用建议",
            "tags": ["美妆护肤", "深度测评"],
            "citations_used": ["护肤个护与食品母婴类目温和沟通指引"],
        },
    }


def test_audit_rules_catches_forbidden_words() -> None:
    copies = _valid_copies()
    copies["xiaohongshu"]["title"] = "全网最低！同类目第一好用精华"
    copies["wechat"]["body"] = "一抹根治干皮问题，立竿见影。"

    res = run_rule_audit(copies)
    assert res["passed"] is False
    assert res["rule_score"] < 100
    terms = {v.get("term") for v in res["violations"] if v["type"] == "forbidden_word"}
    assert {"全网最低", "第一", "根治"}.issubset(terms)


def test_audit_rules_catches_platform_format_issues() -> None:
    copies = {
        "xiaohongshu": {
            "title": "太短了",
            "body": "不到八十字的正文",
            "tags": ["#只有一个标签"],
            "citations_used": [],
        },
        "taobao": {
            "title": "",
            "selling_points": [],
            "body": "",
            "citations_used": ["doc"],
        },
    }

    res = run_rule_audit(copies)
    assert res["passed"] is False
    types = {v["type"] for v in res["violations"]}
    assert {
        "length_rule",
        "missing_tags",
        "missing_citations",
        "missing_title",
        "missing_selling_points",
        "missing_body",
    }.issubset(types)


def test_audit_rules_passes_clean_copies() -> None:
    res = run_rule_audit(_valid_copies())
    assert res["passed"] is True
    assert res["violations"] == []
    assert res["rule_score"] == 100


@pytest.mark.asyncio
async def test_llm_router_failover_on_http_500() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        if request.url.host == "primary.test":
            return httpx.Response(500, json={"error": "upstream failure"})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"llm_score": 95, "passed": True, "feedback": "ok"}
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 120, "completion_tokens": 45},
            },
        )

    cfg = Settings(
        primary_llm_provider="deepseek",
        primary_llm_base_url="https://primary.test/v1",
        primary_llm_api_key="pk-test",
        fallback_llm_provider="qwen",
        fallback_llm_base_url="https://fallback.test/v1",
        fallback_llm_api_key="fk-test",
        force_mock_llm=False,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = LLMRouter(runtime_settings=cfg, http_client=client)
        resp = await router.invoke_json(
            task_kind="audit",
            system_prompt="sys",
            user_prompt="usr",
            tier="fast",
        )

    assert calls == ["primary.test", "fallback.test"]
    assert resp.used_fallback is True
    assert resp.is_mock is False
    assert resp.provider == "qwen"
    assert resp.content_json["passed"] is True
    assert resp.prompt_tokens == 120
    assert resp.completion_tokens == 45


@pytest.mark.asyncio
async def test_llm_router_failover_on_timeout() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        if request.url.host == "primary.test":
            raise httpx.ReadTimeout("simulated timeout", request=request)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"selling_points": ["A", "B"]}'}}],
                "usage": {"prompt_tokens": 80, "completion_tokens": 30},
            },
        )

    cfg = Settings(
        primary_llm_provider="deepseek",
        primary_llm_base_url="https://primary.test/v1",
        primary_llm_api_key="pk-test",
        fallback_llm_provider="qwen",
        fallback_llm_base_url="https://fallback.test/v1",
        fallback_llm_api_key="fk-test",
        force_mock_llm=False,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = LLMRouter(runtime_settings=cfg, http_client=client)
        resp = await router.invoke_json(
            task_kind="analyze",
            system_prompt="sys",
            user_prompt="usr",
            tier="fast",
        )

    assert calls == ["primary.test", "fallback.test"]
    assert resp.used_fallback is True
    assert resp.provider == "qwen"
    assert resp.content_json["selling_points"] == ["A", "B"]


@pytest.mark.asyncio
async def test_workflow_audit_self_correction_loop(isolated_env: Path) -> None:
    task_id = str(uuid.uuid4())
    thread_id = f"thread-{task_id[:12]}"
    platforms = ["xiaohongshu", "taobao", "wechat"]

    async with db_session.async_session_maker() as session:
        session.add(
            Task(
                id=task_id,
                thread_id=thread_id,
                title="透润修护玻尿酸精华液 30ml",
                source_type="sample",
                source_input="sample-01",
                sample_id="sample-01",
                platforms_json=platforms,
                use_cache=False,
                status="RUNNING",
            )
        )
        await session.commit()

    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {
        "task_id": task_id,
        "thread_id": thread_id,
        "source_type": "sample",
        "sample_id": "sample-01",
        "use_cache": False,
        "target_platforms": platforms,
        "all_platforms": platforms,
        "revision_round": 0,
        "run_seq": 0,
    }

    async with get_checkpointer() as checkpointer:
        workflow = build_workflow(checkpointer=checkpointer)
        await workflow.ainvoke(initial_state, config=config)
        snap = await workflow.aget_state(config)

    assert snap.next == ("human_review",)
    assert snap.values["revision_round"] == 1
    assert snap.values["audit_passed"] is True
    assert snap.values["audit_score"] >= 85

    # Verify round-1 copies have zero forbidden words
    for copy in snap.values["copies"].values():
        combined = f"{copy.get('title', '')} {copy.get('body', '')}"
        for bad in ("第一", "全网最低", "根治"):
            assert bad not in combined

    # Verify TaskNodeRun captured round 0 fail -> round 1 pass
    async with db_session.async_session_maker() as session:
        runs = (
            (
                await session.execute(
                    select(TaskNodeRun)
                    .where(TaskNodeRun.task_id == task_id)
                    .order_by(TaskNodeRun.run_seq.asc())
                )
            )
            .scalars()
            .all()
        )
        audit_runs = [r for r in runs if r.node_name == "audit"]
        copy_runs = [r for r in runs if r.node_name == "copywrite"]

        assert len(audit_runs) == 2
        assert audit_runs[0].attempt == 1
        assert audit_runs[0].output_json["passed"] is False
        assert audit_runs[1].attempt == 2
        assert audit_runs[1].output_json["passed"] is True

        assert len(copy_runs) == 6  # 3 platforms x 2 rounds
        assert sum(1 for r in copy_runs if r.attempt == 1) == 3
        assert sum(1 for r in copy_runs if r.attempt == 2) == 3
