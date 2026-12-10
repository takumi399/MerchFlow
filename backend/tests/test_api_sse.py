"""End-to-end FastAPI + SSE live/replay + HITL review + export + metrics API tests."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.main import app


async def _wait_for_status(
    client: httpx.AsyncClient,
    task_id: str,
    expected_statuses: set[str],
    timeout_s: float = 10.0,
) -> dict:
    deadline = asyncio.get_running_loop().time() + timeout_s
    last_data: dict = {}
    while asyncio.get_running_loop().time() < deadline:
        resp = await client.get(f"/api/v1/tasks/{task_id}")
        assert resp.status_code == 200
        last_data = resp.json()
        if last_data["status"] in expected_statuses:
            return last_data
        await asyncio.sleep(0.05)
    raise AssertionError(
        f"Task {task_id} did not reach {expected_statuses}; last={last_data.get('status')}"
    )


def _parse_sse_body(raw_text: str) -> list[dict]:
    events: list[dict] = []
    current: dict[str, str] = {}
    for line in raw_text.splitlines():
        if not line.strip():
            if "data" in current:
                events.append(json.loads(current["data"]))
            current = {}
            continue
        if ":" in line:
            field, val = line.split(":", 1)
            current[field.strip()] = val.strip()
    if "data" in current:
        events.append(json.loads(current["data"]))
    return events


@pytest.mark.asyncio
async def test_full_api_sse_hitl_export_and_metrics_flow(
    isolated_env: Path,
) -> None:
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. Health & Samples
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            health_data = health.json()
            assert health_data["status"] == "ok"
            assert health_data["db"] == "sqlite"
            assert health_data["mock_llm"] is True
            assert "primary_model" in health_data

            samples = await client.get("/api/v1/samples")
            assert samples.status_code == 200
            sample_list = samples.json()
            assert len(sample_list) == 10
            assert sample_list[0]["id"] == "sample-01"

            # 2. Knowledge API CRUD + search
            kb_list = await client.get("/api/v1/knowledge")
            assert kb_list.status_code == 200
            assert len(kb_list.json()) >= 10

            kb_add = await client.post(
                "/api/v1/knowledge",
                json={
                    "title": "API 测试补充规范",
                    "category": "brand_guideline",
                    "content": "坚持客观表达与数据来源透明。",
                    "tags": ["测试规范"],
                },
            )
            assert kb_add.status_code == 201
            doc_id = kb_add.json()["id"]

            kb_search = await client.post(
                "/api/v1/knowledge/search",
                json={"query": "广告法 禁用词", "top_k": 3},
            )
            assert kb_search.status_code == 200
            assert len(kb_search.json()) >= 1

            kb_del = await client.delete(f"/api/v1/knowledge/{doc_id}")
            assert kb_del.status_code == 200
            assert kb_del.json()["deleted"] is True

            # 3. Create task & drive HITL review concurrently while streaming live SSE
            create_resp = await client.post(
                "/api/v1/tasks",
                json={
                    "source_type": "sample",
                    "sample_id": "sample-01",
                    "platforms": ["xiaohongshu", "taobao", "wechat"],
                    "use_cache": True,
                },
            )
            assert create_resp.status_code == 201
            created = create_resp.json()
            task_id = created["task_id"]
            assert created["status"] == "PENDING"

            async def _approve_when_ready() -> dict:
                wait_detail = await _wait_for_status(
                    client, task_id, {"WAITING_REVIEW"}
                )
                assert wait_detail["revision_round"] == 1
                assert wait_detail["state"]["audit_passed"] is True
                assert len(wait_detail["node_runs"]) >= 10
                assert wait_detail["metrics"]["total_tokens"] > 0

                review_resp = await client.post(
                    f"/api/v1/tasks/{task_id}/review",
                    json={"action": "approve"},
                )
                assert review_resp.status_code == 200
                assert review_resp.json()["status"] == "RUNNING"
                return wait_detail

            approver = asyncio.create_task(_approve_when_ready())
            stream_resp = await client.get(f"/api/v1/tasks/{task_id}/stream")
            await approver

            assert stream_resp.status_code == 200
            all_events = _parse_sse_body(stream_resp.text)
            event_types = [e["event_type"] for e in all_events]
            assert "task_started" in event_types
            assert "audit_failed" in event_types
            assert "audit_passed" in event_types
            assert "waiting_review" in event_types
            assert "review_resumed" in event_types
            assert event_types[-1] == "task_completed"

            ids = [e["id"] for e in all_events]
            assert ids == sorted(ids)
            waiting_id = next(
                e["id"] for e in all_events if e["event_type"] == "waiting_review"
            )

            # 4. Verify completed task state + exports + preserved revision_round
            detail_done = await _wait_for_status(client, task_id, {"COMPLETED"})
            assert detail_done["revision_round"] == 1
            assert detail_done["metrics"]["revision_round"] == 1
            assert detail_done["state"]["revision_round"] == 1
            assert len(detail_done["exports"]) == 2

            # 5. SSE replay via after_id query param and Last-Event-ID header
            replay_resp = await client.get(
                f"/api/v1/tasks/{task_id}/stream?after_id={waiting_id}"
            )
            assert replay_resp.status_code == 200
            replay_events = _parse_sse_body(replay_resp.text)
            assert len(replay_events) >= 3
            assert all(e["id"] > waiting_id for e in replay_events)
            replay_types = [e["event_type"] for e in replay_events]
            assert "review_resumed" in replay_types
            assert "task_completed" in replay_types

            hdr_replay_resp = await client.get(
                f"/api/v1/tasks/{task_id}/stream",
                headers={"Last-Event-ID": str(waiting_id)},
            )
            assert hdr_replay_resp.status_code == 200
            hdr_events = _parse_sse_body(hdr_replay_resp.text)
            assert [e["id"] for e in hdr_events] == [e["id"] for e in replay_events]

            # 6. Export downloads (.xlsx & .md)
            xlsx_resp = await client.get(f"/api/v1/tasks/{task_id}/export?format=xlsx")
            assert xlsx_resp.status_code == 200
            assert "spreadsheetml.sheet" in xlsx_resp.headers["content-type"]
            assert len(xlsx_resp.content) > 1000

            md_resp = await client.get(f"/api/v1/tasks/{task_id}/export?format=md")
            assert md_resp.status_code == 200
            assert "text/markdown" in md_resp.headers["content-type"]
            assert "透润修护玻尿酸精华液" in md_resp.text

            # 7. Metrics summary & task list
            tasks_list = await client.get("/api/v1/tasks")
            assert tasks_list.status_code == 200
            assert any(t["id"] == task_id for t in tasks_list.json())

            metrics_resp = await client.get("/api/v1/metrics/summary")
            assert metrics_resp.status_code == 200
            m = metrics_resp.json()
            assert m["total_tasks"] >= 1
            assert m["completed_tasks"] >= 1
            assert m["total_tokens"] > 0
            assert m["total_cost_cny"] > 0
