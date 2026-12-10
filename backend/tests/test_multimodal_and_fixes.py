"""Tests for audited bug fixes, parallel copywrite, image upload, and vision-to-copy workflow."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from langgraph.types import Command
from openpyxl import load_workbook

from app.config import Settings
from app.main import app
from app.services.audit_rules import run_rule_audit
from app.services.export_service import export_task_artifacts
from app.services.llm_router import LLMRouter, _compute_cost_cny

# Minimal valid 1x1 PNG bytes
_TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc`\x00\x00\x00\x02\x00\x01"
    b"\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_audit_rules_allows_natural_collocations_while_catching_violations() -> None:
    clean_copies = {
        "xiaohongshu": {
            "title": "第一周实测｜第一次用这瓶精华，唯一缺点是容量太小",
            "body": (
                "第一眼看到磨砂玻璃瓶就很有质感，绝对不是滤镜特效，使用第一天水润度就很明显，"
                "坚持涂抹一周后肤感稳定，适合敏感肌日常维稳保湿，没有刺痛感。" * 2
            ),
            "tags": ["#真实测评", "#护肤日常"],
            "citations_used": ["护肤个护与食品母婴类目温和沟通指引"],
        }
    }
    res_clean = run_rule_audit(clean_copies)
    assert res_clean["passed"] is True
    assert res_clean["violations"] == []

    bad_copies = {
        "xiaohongshu": {
            **clean_copies["xiaohongshu"],
            "title": "全网第一好用！唯一正品精华",
        }
    }
    res_bad = run_rule_audit(bad_copies)
    assert res_bad["passed"] is False
    terms = {v.get("term") for v in res_bad["violations"] if v["type"] == "forbidden_word"}
    assert {"第一", "唯一"}.issubset(terms)


def test_tiered_cost_differentiates_flash_vs_pro() -> None:
    flash_cost = _compute_cost_cny("deepseek", 1000, 1000, model="deepseek-flash")
    pro_cost = _compute_cost_cny("deepseek", 1000, 1000, model="deepseek-v4-pro")
    assert flash_cost < pro_cost
    assert flash_cost == 0.0025
    assert pro_cost == 0.01


@pytest.mark.asyncio
async def test_llm_router_retries_once_on_malformed_json() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"bad": "unterminated'}}]},
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "selling_points": ["实拍清晰"],
                                    "target_audience": "日常通勤族",
                                    "tone_guidance": "真诚",
                                    "compliance_notes": [],
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 50, "completion_tokens": 30},
            },
        )

    cfg = Settings(
        primary_llm_provider="deepseek",
        primary_llm_base_url="https://api.deepseek.test",
        primary_llm_api_key="test-key",
        primary_fast_model="deepseek-flash",
        force_mock_llm=False,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = LLMRouter(runtime_settings=cfg, http_client=client)
        resp = await router.invoke_json("analyze", "sys", "usr", tier="fast")

    assert attempts == 2
    assert resp.content_json["selling_points"] == ["实拍清晰"]


@pytest.mark.asyncio
async def test_upload_image_validation_and_multimodal_workflow_with_events(
    isolated_env: Path,
) -> None:
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. Reject invalid file magic bytes
            bad_up = await client.post(
                "/api/v1/uploads/images",
                files={"files": ("evil.png", b"not-an-image", "image/png")},
            )
            assert bad_up.status_code == 400

            # 2. Path traversal guard on GET
            trav = await client.get("/api/v1/uploads/..%2F..%2Fconfig.py")
            assert trav.status_code == 404

            # 3. Valid PNG upload
            good_up = await client.post(
                "/api/v1/uploads/images",
                files={"files": ("serum.png", _TINY_PNG, "image/png")},
            )
            assert good_up.status_code == 201
            uploaded = good_up.json()
            assert len(uploaded) == 1
            img_url = uploaded[0]["url"]
            assert img_url.startswith("/api/v1/uploads/")

            img_get = await client.get(img_url)
            assert img_get.status_code == 200
            assert img_get.headers["content-type"].startswith("image/png")

            # 4. Run image-to-viral-copy task with contrast_hook style
            create_resp = await client.post(
                "/api/v1/tasks",
                json={
                    "source_type": "image",
                    "image_urls": [img_url],
                    "raw_text": "玻尿酸维稳修护精华液 ¥198",
                    "viral_style": "contrast_hook",
                    "platforms": ["xiaohongshu", "taobao", "wechat"],
                    "use_cache": True,
                },
            )
            assert create_resp.status_code == 201
            task_id = create_resp.json()["task_id"]

            detail = {}
            for _ in range(100):
                r = await client.get(f"/api/v1/tasks/{task_id}")
                detail = r.json()
                if detail["status"] == "WAITING_REVIEW":
                    break
                await asyncio.sleep(0.05)

            assert detail["status"] == "WAITING_REVIEW"
            assert detail["state"]["viral_style"] == "contrast_hook"
            assert detail["state"]["product"]["image_urls"] == [img_url]
            assert detail["node_runs"][0]["node_name"] == "ingest"
            assert detail["node_runs"][0]["model"]

            # 5. Approve and check persisted /events endpoint for COMPLETED task
            rev = await client.post(
                f"/api/v1/tasks/{task_id}/review",
                json={"action": "approve"},
            )
            assert rev.status_code == 200

            for _ in range(100):
                r = await client.get(f"/api/v1/tasks/{task_id}")
                detail = r.json()
                if detail["status"] == "COMPLETED":
                    break
                await asyncio.sleep(0.05)
            assert detail["status"] == "COMPLETED"

            events_resp = await client.get(f"/api/v1/tasks/{task_id}/events")
            assert events_resp.status_code == 200
            events = events_resp.json()
            assert len(events) >= 10
            assert events[-1]["event_type"] == "task_completed"


@pytest.mark.asyncio
async def test_multifile_upload_failure_leaves_zero_orphans_and_rejects_oversize(
    isolated_env: Path,
) -> None:
    upload_dir = isolated_env / "uploads"
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # First file is valid PNG, second file has invalid magic bytes -> 400 & 0 files written
            resp = await client.post(
                "/api/v1/uploads/images",
                files=[
                    ("files", ("good.png", _TINY_PNG, "image/png")),
                    ("files", ("bad.png", b"not-an-image-bytes", "image/png")),
                ],
            )
            assert resp.status_code == 400
            assert list(upload_dir.iterdir()) == []

            # Oversized (> 5 MB) file rejected cleanly with 0 orphans
            too_big = _TINY_PNG + (b"\x00" * (5 * 1024 * 1024 + 1024))
            big_resp = await client.post(
                "/api/v1/uploads/images",
                files=[
                    ("files", ("good.png", _TINY_PNG, "image/png")),
                    ("files", ("huge.png", too_big, "image/png")),
                ],
            )
            assert big_resp.status_code == 400
            assert list(upload_dir.iterdir()) == []


def test_export_escapes_excel_formula_injection(tmp_path: Path) -> None:
    state = {
        "product": {
            "title": "=CMD|' /C calc'!A0",
            "category": "+SUM(1,2)",
            "price": "-99",
        },
        "selling_points": ["@evil_macro()", "\tTAB_INJECT", "\rCR_INJECT"],
        "target_audience": "=HYPERLINK(\"http://evil.test\",\"click\")",
        "tone_guidance": "正常文本",
        "compliance_notes": ["=1+1"],
        "copies": {
            "xiaohongshu": {
                "title": "=2+2",
                "body": "+body_formula",
                "tags": ["@tag"],
                "citations_used": ["-ref"],
            }
        },
        "rag_citations": [],
        "audit_passed": True,
        "audit_score": 95,
        "audit_violations": [],
        "revision_round": 0,
    }
    paths = export_task_artifacts(
        task_id="task-formula-safe",
        task_title="=MALICIOUS()",
        state=state,
        metrics={},
        export_dir=str(tmp_path),
    )
    wb = load_workbook(paths["xlsx"])
    ws1 = wb["概览与指标"]
    ws2 = wb["卖点分析"]
    ws3 = wb["多平台文案"]

    ws1_vals = [row[1] for row in ws1.iter_rows(min_row=2, values_only=True)]
    assert "'=MALICIOUS()" in ws1_vals
    assert "'=CMD|' /C calc'!A0" in ws1_vals
    assert "'+SUM(1,2)" in ws1_vals
    assert "'-99" in ws1_vals

    ws2_vals = [row[1] for row in ws2.iter_rows(min_row=2, values_only=True)]
    assert "'@evil_macro()" in ws2_vals
    assert "'\tTAB_INJECT" in ws2_vals
    assert any(isinstance(v, str) and v.startswith("'") and "CR_INJECT" in v for v in ws2_vals)
    assert "'=1+1" in ws2_vals

    ws3_row = list(ws3.iter_rows(min_row=2, max_row=2, values_only=True))[0]
    assert ws3_row[1] == "'=2+2"
    assert ws3_row[2] == "'+body_formula"
    assert ws3_row[4] == "'-ref"
