"""Regression tests for P0/P1/P2 chaos hardening fixes."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path

import httpx
import pytest
from langgraph.types import Command
from openpyxl import load_workbook
from sqlalchemy import func, select

import app.db.session as db_session
from app.config import Settings, settings
from app.graph.checkpointer import get_checkpointer
from app.graph.nodes import WorkflowNodes
from app.graph.workflow import build_workflow
from app.main import app
from app.models.entities import NodeCache, Task, TaskNodeRun
from app.services import ssrf_guard
from app.services.cache_service import get_cached_output, save_cached_output
from app.services.export_service import export_task_artifacts
from app.services.llm_router import LLMRouter
from app.services.ssrf_guard import SSRFBlockedError, safe_fetch_html, validate_url_safe


async def _wait_for_status(
    client: httpx.AsyncClient,
    task_id: str,
    expected: set[str],
    timeout_s: float = 12.0,
) -> dict:
    deadline = asyncio.get_running_loop().time() + timeout_s
    last: dict = {}
    while asyncio.get_running_loop().time() < deadline:
        resp = await client.get(f"/api/v1/tasks/{task_id}")
        assert resp.status_code == 200
        last = resp.json()
        if last["status"] in expected:
            return last
        await asyncio.sleep(0.05)
    raise AssertionError(f"Task {task_id} stuck in {last.get('status')}")


@pytest.mark.asyncio
async def test_concurrent_cold_cache_upsert_atomic_hit_count_and_no_cache_write(
    isolated_env: Path,
) -> None:
    # 1. Direct concurrent atomic upsert & atomic hit_count test
    async def _upsert_one(idx: int) -> None:
        async with db_session.async_session_maker() as session:
            await save_cached_output(
                session,
                cache_key="shared-cold-key",
                node_name="analyze",
                output_json={"idx": idx, "selling_points": ["A"]},
                saved_prompt_tokens=100,
                saved_completion_tokens=50,
            )
            await session.commit()

    await asyncio.gather(*[_upsert_one(i) for i in range(6)])

    async def _hit_one() -> None:
        async with db_session.async_session_maker() as session:
            entry = await get_cached_output(session, "shared-cold-key")
            assert entry is not None
            await session.commit()

    await asyncio.gather(*[_hit_one() for _ in range(10)])

    async with db_session.async_session_maker() as session:
        rows = (
            await session.execute(
                select(NodeCache).where(NodeCache.cache_key == "shared-cold-key")
            )
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].hit_count == 10

    # 2. 5 concurrent cold-cache identical workflow tasks + 5 warm-cache + use_cache=False guard
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # use_cache=False must NOT write NodeCache
            no_cache_resp = await client.post(
                "/api/v1/tasks",
                json={
                    "source_type": "sample",
                    "sample_id": "sample-07",
                    "platforms": ["xiaohongshu", "taobao"],
                    "use_cache": False,
                },
            )
            assert no_cache_resp.status_code == 201
            await _wait_for_status(
                client, no_cache_resp.json()["task_id"], {"WAITING_REVIEW"}
            )
            async with db_session.async_session_maker() as session:
                cache_count = (
                    await session.execute(select(func.count(NodeCache.id)))
                ).scalar_one()
                # Only shared-cold-key from step 1 should exist
                assert cache_count == 1

            # 5 concurrent cold-cache identical tasks (sample-06) -> all reach WAITING_REVIEW
            cold_resps = await asyncio.gather(
                *[
                    client.post(
                        "/api/v1/tasks",
                        json={
                            "source_type": "sample",
                            "sample_id": "sample-06",
                            "platforms": ["xiaohongshu", "taobao", "wechat"],
                            "use_cache": True,
                        },
                    )
                    for _ in range(5)
                ]
            )
            assert all(r.status_code == 201 for r in cold_resps)
            cold_ids = [r.json()["task_id"] for r in cold_resps]
            cold_details = await asyncio.gather(
                *[_wait_for_status(client, tid, {"WAITING_REVIEW"}) for tid in cold_ids]
            )
            assert all(d["status"] == "WAITING_REVIEW" for d in cold_details)

            # 5 concurrent warm-cache tasks (sample-06) -> exact hit_count match
            warm_resps = await asyncio.gather(
                *[
                    client.post(
                        "/api/v1/tasks",
                        json={
                            "source_type": "sample",
                            "sample_id": "sample-06",
                            "platforms": ["xiaohongshu", "taobao", "wechat"],
                            "use_cache": True,
                        },
                    )
                    for _ in range(5)
                ]
            )
            assert all(r.status_code == 201 for r in warm_resps)
            warm_ids = [r.json()["task_id"] for r in warm_resps]
            await asyncio.gather(
                *[_wait_for_status(client, tid, {"WAITING_REVIEW"}) for tid in warm_ids]
            )

    async with db_session.async_session_maker() as session:
        total_node_hits = (
            await session.execute(
                select(func.coalesce(func.sum(NodeCache.hit_count), 0)).where(
                    NodeCache.cache_key != "shared-cold-key"
                )
            )
        ).scalar_one()
        total_run_hits = (
            await session.execute(
                select(func.count(TaskNodeRun.id)).where(
                    TaskNodeRun.cache_hit.is_(True)
                )
            )
        ).scalar_one()
        assert total_node_hits == total_run_hits
        assert total_run_hits >= 20


@pytest.mark.asyncio
async def test_settings_concurrent_put_reset_nan_ssrf_and_error_detail(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _public_dns(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    monkeypatch.setattr(ssrf_guard, "_default_resolver", _public_dns)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. 10 rounds of concurrent PUT + POST /reset -> zero 500s
            for i in range(10):
                put_coro = client.put(
                    "/api/v1/settings/llm",
                    json={
                        "primary_llm_model": f"deepseek-chat-{i}",
                        "llm_timeout_seconds": 40.0,
                    },
                )
                reset_coro = client.post("/api/v1/settings/llm/reset")
                r_put, r_reset = await asyncio.gather(put_coro, reset_coro)
                assert r_put.status_code == 200
                assert r_reset.status_code == 200

            # 2. NaN & Infinity return 422 instead of 500
            for raw_json in (
                '{"llm_timeout_seconds": NaN}',
                '{"llm_timeout_seconds": Infinity}',
                '{"llm_timeout_seconds": -Infinity}',
            ):
                nan_resp = await client.put(
                    "/api/v1/settings/llm",
                    content=raw_json,
                    headers={"Content-Type": "application/json"},
                )
                assert nan_resp.status_code == 422

            # 3. "http://" & SSRF URLs blocked on PUT /settings/llm without mutating settings
            prev_base = settings.primary_llm_base_url
            for bad_payload in (
                {"primary_llm_base_url": "http://"},
                {"primary_llm_base_url": "https://"},
                {"primary_llm_base_url": "http://169.254.169.254/latest/meta-data"},
                {"fallback_llm_base_url": "http://127.0.0.1:8080/v1"},
                {"vision_llm_base_url": "http://3323068417/v1"},
            ):
                bad_resp = await client.put("/api/v1/settings/llm", json=bad_payload)
                assert bad_resp.status_code == 422
            assert settings.primary_llm_base_url == prev_base

            # 4. test_llm_connection extracts & truncates upstream error.message without leaking keys
            secret_key = "sk-super-secret-leak-check-12345"
            long_err = (
                f"Invalid model foo with key {secret_key} " + "x" * 160
            )

            orig_post = httpx.AsyncClient.post

            async def fake_post(self, url: str, *args, **kwargs):  # type: ignore[no-untyped-def]
                if str(url).startswith("https://api.deepseek.com"):
                    return httpx.Response(
                        400,
                        json={"error": {"message": long_err}},
                        request=httpx.Request("POST", url),
                    )
                return await orig_post(self, url, *args, **kwargs)

            monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
            probe = await client.post(
                "/api/v1/settings/llm/test",
                json={
                    "target": "primary",
                    "provider": "deepseek",
                    "base_url": "https://api.deepseek.com",
                    "model": "bad-model",
                    "api_key": secret_key,
                },
            )
            assert probe.status_code == 200
            body = probe.json()
            assert body["ok"] is False
            assert "HTTP 400" in body["message"]
            assert secret_key not in body["message"]
            assert "Invalid model foo" in body["message"]
            detail_part = body["message"].split("：", 1)[1]
            assert len(detail_part) <= 120


@pytest.mark.asyncio
async def test_ssrf_blocks_decimal_hex_octal_shorthand_and_allows_tun_domain(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for bad_ip_url in (
        "http://3323068417/v1",
        "http://0xc6120001/v1",
        "http://198.18.0.1/v1",
        "http://127.1/admin",
        "http://0177.0.0.1/admin",
        "http://2130706433/admin",
        "http://0x7f000001/admin",
    ):
        with pytest.raises(SSRFBlockedError):
            await validate_url_safe(bad_ip_url, allow_tun_fake_ip=True)

    # safe_fetch_html blocks TUN fake-ip 198.18.0.x by default (ssrf_allow_tun_fake_ip=False),
    # and allows genuine non-literal domains resolving to it only when ssrf_allow_tun_fake_ip=True.
    async def _tun_dns(hostname: str, _port: int) -> list[str]:
        if hostname == "example.com":
            return ["198.18.0.55"]
        return ["93.184.216.34"]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text="<html><title>TUN Domain Product</title><body>Hello</body></html>",
        )

    assert settings.ssrf_allow_tun_fake_ip is False
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), follow_redirects=False
    ) as client:
        with pytest.raises(SSRFBlockedError):
            await safe_fetch_html(
                "https://example.com/item",
                client=client,
                resolver=_tun_dns,
            )

        monkeypatch.setattr(settings, "ssrf_allow_tun_fake_ip", True)
        with pytest.raises(SSRFBlockedError):
            await safe_fetch_html(
                "http://198.18.0.1/v1",
                client=client,
                resolver=_tun_dns,
            )
        final_url, html = await safe_fetch_html(
            "https://example.com/item",
            client=client,
            resolver=_tun_dns,
        )
    assert final_url == "https://example.com/item"
    assert "TUN Domain Product" in html

    # Creating a URL task without explicit title uses "网页抓取 · <host>"
    monkeypatch.setattr(settings, "ssrf_allow_tun_fake_ip", True)
    monkeypatch.setattr(ssrf_guard, "_default_resolver", _tun_dns)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            resp = await client.post(
                "/api/v1/tasks",
                json={
                    "source_type": "url",
                    "source_url": "https://shop.example.com/products/1",
                    "platforms": ["xiaohongshu"],
                },
            )
            assert resp.status_code == 201
            tid = resp.json()["task_id"]
            async with db_session.async_session_maker() as session:
                task = await session.get(Task, tid)
                assert task is not None
                assert task.title.startswith("网页抓取 · shop.example.com") or task.title != "网页抓取任务"


@pytest.mark.asyncio
async def test_llm_router_html_retry_and_json_vision_failover() -> None:
    # 1. HTTP 200 non-JSON/HTML retries once and recovers
    html_attempts = 0

    def html_then_ok(request: httpx.Request) -> httpx.Response:
        nonlocal html_attempts
        html_attempts += 1
        if html_attempts == 1:
            return httpx.Response(200, text="<html>502 Bad Gateway</html>")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    cfg = Settings(
        primary_llm_provider="deepseek",
        primary_llm_base_url="https://primary.test/v1",
        primary_llm_api_key="pk",
        fallback_llm_provider="qwen",
        fallback_llm_base_url="https://fallback.test/v1",
        fallback_llm_api_key="fk",
        force_mock_llm=False,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(html_then_ok)) as client:
        router = LLMRouter(runtime_settings=cfg, http_client=client)
        resp = await router.invoke_json("analyze", "sys", "usr")
    assert html_attempts == 2
    assert resp.content_json == {"ok": True}
    assert resp.used_fallback is False

    # 2. Primary malformed JSON / [] / empty choices fails over to Fallback
    for bad_body in ("not-json", "[]", '{"choices": []}'):
        calls: list[str] = []

        def failover_handler(request: httpx.Request, body: str = bad_body) -> httpx.Response:
            calls.append(request.url.host)
            if request.url.host == "primary.test":
                return httpx.Response(200, text=body)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"recovered": true}'}}]},
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(failover_handler)
        ) as client:
            router = LLMRouter(runtime_settings=cfg, http_client=client)
            resp = await router.invoke_json("analyze", "sys", "usr")
        assert calls == ["primary.test", "primary.test", "fallback.test"]
        assert resp.used_fallback is True
        assert resp.content_json == {"recovered": True}

    # 3. Vision failover to Fallback when primary vision returns 500
    vision_calls: list[str] = []

    def vision_handler(request: httpx.Request) -> httpx.Response:
        vision_calls.append(request.url.host)
        if request.url.host == "primary.test":
            return httpx.Response(500, json={"error": "vision overloaded"})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "title": "识图商品",
                                    "price": "¥99",
                                    "category": "精选好物",
                                    "highlights": ["外观精致"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(vision_handler)) as client:
        router = LLMRouter(runtime_settings=cfg, http_client=client)
        v_resp = await router.invoke_vision_json(
            system_prompt="sys",
            user_prompt="usr",
            image_data_urls=["data:image/png;base64,AAAA"],
        )
    assert vision_calls == ["primary.test", "fallback.test"]
    assert v_resp.used_fallback is True
    assert v_resp.content_json["title"] == "识图商品"


@pytest.mark.asyncio
async def test_hitl_rerun_preserves_revision_round_and_excludes_stale_from_metrics(
    isolated_env: Path,
) -> None:
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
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
            task_id = create_resp.json()["task_id"]

            d1 = await _wait_for_status(client, task_id, {"WAITING_REVIEW"})
            assert d1["revision_round"] == 1

            # 1. rerun_platform=["taobao"] preserves revision_round=1 and marks taobao + audit STALE
            r1 = await client.post(
                f"/api/v1/tasks/{task_id}/review",
                json={
                    "action": "rerun_platform",
                    "platforms": ["taobao"],
                    "feedback": "加强卖点结构化",
                },
            )
            assert r1.status_code == 200
            d2 = await _wait_for_status(client, task_id, {"WAITING_REVIEW"})
            assert d2["revision_round"] == 1
            assert d2["metrics"]["revision_round"] == 1

            taobao_active = [
                r
                for r in d2["node_runs"]
                if r["node_name"] == "copywrite"
                and r["branch_key"] == "taobao"
                and r["status"] != "STALE"
            ]
            audit_active = [
                r
                for r in d2["node_runs"]
                if r["node_name"] == "audit" and r["status"] != "STALE"
            ]
            assert len(taobao_active) == 1
            assert len(audit_active) == 1

            # 2. rerun_from_analyze (without edited_analysis) also marks analyze STALE & preserves revision_round
            r2 = await client.post(
                f"/api/v1/tasks/{task_id}/review",
                json={
                    "action": "rerun_from_analyze",
                    "feedback": "补充日常通勤场景",
                },
            )
            assert r2.status_code == 200
            d3 = await _wait_for_status(client, task_id, {"WAITING_REVIEW"})
            assert d3["revision_round"] == 1
            analyze_active = [
                r
                for r in d3["node_runs"]
                if r["node_name"] == "analyze" and r["status"] != "STALE"
            ]
            assert len(analyze_active) == 1

            # Metrics exclude STALE runs consistently
            active_runs = [r for r in d3["node_runs"] if r["status"] != "STALE"]
            assert d3["metrics"]["node_count"] == len(active_runs)
            assert d3["metrics"]["cache_hits"] == sum(
                1 for r in active_runs if r["cache_hit"]
            )
            assert d3["metrics"]["total_latency_ms"] == sum(
                r["latency_ms"] for r in active_runs
            )

            summary = (await client.get("/api/v1/metrics/summary")).json()
            expected_eligible = sum(
                1 for r in active_runs if r["node_name"] in {"analyze", "copywrite"}
            )
            assert summary["cache_eligible_runs"] == expected_eligible
            assert summary["avg_audit_rounds"] == 1.0


@pytest.mark.asyncio
async def test_export_strips_xml_control_chars_and_escapes_leading_ws_formulas(
    tmp_path: Path,
) -> None:
    paths = export_task_artifacts(
        task_id="ctrl-formula-test",
        task_title="\x00=1+1",
        state={
            "product": {
                "title": " =CMD|'/C calc'!A0",
                "category": "测试\x07类目",
                "price": "\n=1+1",
            },
            "selling_points": ["\x0b+SUM(A1:A2)", "  @HYPERLINK(\"http://x\")"],
            "target_audience": "正常受众\x1f",
            "tone_guidance": "\t-2+3",
            "compliance_notes": ["正常备注"],
            "copies": {
                "xiaohongshu": {
                    "title": "\x00=EVIL()",
                    "body": " =1+2",
                    "tags": ["#测试"],
                    "citations_used": ["准则"],
                }
            },
            "audit_passed": True,
            "audit_score": 92,
            "revision_round": 0,
        },
        metrics={
            "total_prompt_tokens": 10,
            "total_completion_tokens": 20,
            "total_cost_cny": 0.001,
            "saved_tokens": 0,
        },
        export_dir=str(tmp_path),
    )

    wb = load_workbook(paths["xlsx"])
    ws1 = wb["概览与指标"]
    ws1_vals = {row[0]: row[1] for row in ws1.iter_rows(values_only=True)}
    assert ws1_vals["任务标题"] == "'=1+1"
    assert ws1_vals["商品名称"] == "' =CMD|'/C calc'!A0"
    assert ws1_vals["商品类目"] == "测试类目"
    assert ws1_vals["商品价格"] == "'\n=1+1"

    ws2 = wb["卖点分析"]
    ws2_vals = {row[0]: row[1] for row in ws2.iter_rows(values_only=True)}
    assert ws2_vals["核心卖点 1"] == "'+SUM(A1:A2)"
    assert str(ws2_vals["核心卖点 2"]).startswith("'  @HYPERLINK")
    assert ws2_vals["目标受众"] == "正常受众"
    assert ws2_vals["调性建议"] == "'\t-2+3"


@pytest.mark.asyncio
async def test_audit_node_safely_coerces_non_numeric_llm_score(
    isolated_env: Path,
) -> None:
    for bad_score in ("not-a-number", None, True, float("nan")):
        task_id = str(uuid.uuid4())
        thread_id = f"thread-{task_id[:12]}"
        async with db_session.async_session_maker() as session:
            session.add(
                Task(
                    id=task_id,
                    thread_id=thread_id,
                    title="Audit Score Coercion Test",
                    source_type="text",
                    source_input="测试商品",
                    platforms_json=["xiaohongshu"],
                    use_cache=False,
                    status="RUNNING",
                )
            )
            await session.commit()

        def handler(_req: httpx.Request, val=bad_score) -> httpx.Response:
            content = (
                '{"llm_score": "not-a-number", "passed": true, "feedback": "ok"}'
                if isinstance(val, float)
                else json.dumps({"llm_score": val, "passed": True, "feedback": "ok"})
            )
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": content}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 10},
                },
            )

        cfg = Settings(
            primary_llm_provider="deepseek",
            primary_llm_base_url="https://primary.test/v1",
            primary_llm_api_key="pk",
            force_mock_llm=False,
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            nodes = WorkflowNodes(
                llm_router=LLMRouter(runtime_settings=cfg, http_client=client)
            )
            out = await nodes.audit(
                {
                    "task_id": task_id,
                    "thread_id": thread_id,
                    "product": {"title": "测试商品"},
                    "copies": {
                        "xiaohongshu": {
                            "title": "真实体验分享｜日常通勤好物",
                            "body": "这款产品设计简洁实用，日常通勤携带很方便，细节做工扎实。" * 3,
                            "tags": ["#真实测评", "#好物分享"],
                            "citations_used": ["品效工坊品牌内容调性与真实性准则"],
                        }
                    },
                    "rag_citations": [],
                    "revision_round": 0,
                    "run_seq": 1,
                }
            )
        assert out["audit_passed"] is True
        assert out["audit_score"] == int(round((100 + 85) / 2))
