"""Tests for runtime LLM settings persistence, masking, reset, and connection probe."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

import app.db.session as db_session
from app.config import settings
from app.main import app
from app.models.entities import AppSetting
from app.services import ssrf_guard
from app.services.settings_service import load_persisted_settings, mask_api_key


async def _fake_public_dns(hostname: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


def test_mask_api_key_never_exposes_secret() -> None:
    assert mask_api_key("") == ""
    assert mask_api_key("short") == "••••"
    masked = mask_api_key("sk-1234567890abcdef")
    assert masked == "sk-1••••cdef"
    assert "567890ab" not in masked


@pytest.mark.asyncio
async def test_settings_get_update_persist_reset_and_test_probe(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_key = "sk-test-secret-99887766"
    monkeypatch.setattr(settings, "primary_llm_api_key", secret_key)
    monkeypatch.setattr(settings, "fallback_llm_api_key", "")
    monkeypatch.setattr(ssrf_guard, "_default_resolver", _fake_public_dns)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. GET masks API key and never returns raw secret
            resp = await client.get("/api/v1/settings/llm")
            assert resp.status_code == 200
            data = resp.json()
            assert data["primary_api_key_configured"] is True
            assert data["primary_api_key_masked"] == "sk-t••••7766"
            assert secret_key not in resp.text

            # 2. Invalid base_url fails validation (422)
            bad = await client.put(
                "/api/v1/settings/llm",
                json={"primary_llm_base_url": "ftp://invalid-host"},
            )
            assert bad.status_code == 422

            # 3. PUT updates model, key (only when non-empty), runtime controls, and updates /health
            new_secret = "sk-updated-key-11223344"
            updated = await client.put(
                "/api/v1/settings/llm",
                json={
                    "primary_llm_provider": "qwen",
                    "primary_llm_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                    "primary_llm_model": "qwen-max",
                    "primary_fast_model": "qwen-plus",
                    "primary_llm_api_key": new_secret,
                    "force_mock_llm": False,
                    "llm_timeout_seconds": 45.0,
                    "max_audit_rounds": 3,
                },
            )
            assert updated.status_code == 200
            up_data = updated.json()
            assert up_data["primary_llm_provider"] == "qwen"
            assert up_data["primary_llm_model"] == "qwen-max"
            assert up_data["primary_fast_model"] == "qwen-plus"
            assert up_data["primary_api_key_masked"] == "sk-u••••3344"
            assert up_data["effective_mode"] == "live"
            assert up_data["max_audit_rounds"] == 3
            assert new_secret not in updated.text

            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json()["primary_model"] == "qwen-max"
            assert health.json()["primary_fast_model"] == "qwen-plus"
            assert health.json()["mock_llm"] is False

            # 4. Blank primary_llm_api_key preserves existing key
            keep_resp = await client.put(
                "/api/v1/settings/llm",
                json={
                    "primary_llm_model": "qwen-plus-latest",
                    "primary_llm_api_key": "",
                },
            )
            assert keep_resp.status_code == 200
            assert keep_resp.json()["primary_api_key_configured"] is True
            assert keep_resp.json()["primary_api_key_masked"] == "sk-u••••3344"

            # 5. Persisted DB overrides reload cleanly onto settings
            settings.primary_llm_model = "stale-in-memory"
            async with db_session.async_session_maker() as db:
                await load_persisted_settings(db)
            assert settings.primary_llm_model == "qwen-plus-latest"

            # 6. Clear primary key + verify test probe reports missing key cleanly
            cleared = await client.put(
                "/api/v1/settings/llm",
                json={"clear_primary_api_key": True},
            )
            assert cleared.status_code == 200
            assert cleared.json()["primary_api_key_configured"] is False
            assert cleared.json()["effective_mode"] == "mock"

            probe = await client.post(
                "/api/v1/settings/llm/test",
                json={
                    "target": "primary",
                    "provider": "deepseek",
                    "base_url": "https://api.deepseek.com",
                    "model": "deepseek-flash",
                    "api_key": "",
                },
            )
            assert probe.status_code == 200
            assert probe.json()["ok"] is False
            assert "API Key" in probe.json()["message"]

            # 7. Vision model + optional independent vision URL/Key update & clear
            v_secret = "sk-vis-secret-55667788"
            vis_up = await client.put(
                "/api/v1/settings/llm",
                json={
                    "primary_vision_model": "qwen2.5-vl-72b",
                    "vision_llm_base_url": "https://vision.example.com/v1",
                    "vision_llm_api_key": v_secret,
                },
            )
            assert vis_up.status_code == 200
            vis_data = vis_up.json()
            assert vis_data["primary_vision_model"] == "qwen2.5-vl-72b"
            assert vis_data["vision_llm_base_url"] == "https://vision.example.com/v1"
            assert vis_data["vision_api_key_configured"] is True
            assert vis_data["vision_api_key_masked"] == "sk-v••••7788"
            assert v_secret not in vis_up.text

            h_vis = await client.get("/api/v1/health")
            assert h_vis.status_code == 200
            assert h_vis.json()["primary_vision_model"] == "qwen2.5-vl-72b"

            vis_clear = await client.put(
                "/api/v1/settings/llm",
                json={
                    "vision_llm_base_url": "",
                    "clear_vision_api_key": True,
                },
            )
            assert vis_clear.status_code == 200
            assert vis_clear.json()["vision_llm_base_url"] == ""
            assert vis_clear.json()["vision_api_key_configured"] is False

            # 7b. Blank fallback_llm_base_url="" is allowed (200) & whitespace-only model rejected (422)
            fb_clear = await client.put(
                "/api/v1/settings/llm",
                json={"fallback_llm_base_url": ""},
            )
            assert fb_clear.status_code == 200
            assert fb_clear.json()["fallback_llm_base_url"] == ""

            ws_bad = await client.put(
                "/api/v1/settings/llm",
                json={"primary_llm_model": "   "},
            )
            assert ws_bad.status_code == 422

            # 8. Reset clears app_settings rows and restores baseline defaults
            reset_resp = await client.post("/api/v1/settings/llm/reset")
            assert reset_resp.status_code == 200
            async with db_session.async_session_maker() as db:
                rows = (await db.execute(select(AppSetting))).scalars().all()
                assert rows == []


@pytest.mark.asyncio
async def test_fetch_models_discovery_and_fallback(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "primary_llm_api_key", "")
    monkeypatch.setattr(ssrf_guard, "_default_resolver", _fake_public_dns)
    called_urls: list[str] = []

    async def fake_get(self, url: str, headers=None):  # type: ignore[no-untyped-def]
        called_urls.append(url)
        if url == "https://gateway.example.com/models":
            return httpx.Response(404, request=httpx.Request("GET", url))
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": "deepseek-chat", "owned_by": "deepseek"},
                    {"id": "gpt-4o", "owned_by": "openai"},
                    {"id": "qwen2.5-vl-72b", "owned_by": "qwen"},
                ]
            },
            request=httpx.Request("GET", url),
        )

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # Missing key returns graceful ok=False
            no_key = await client.post(
                "/api/v1/settings/llm/models",
                json={"target": "primary", "base_url": "https://gateway.example.com", "api_key": ""},
            )
            assert no_key.status_code == 200
            assert no_key.json()["ok"] is False
            assert "API Key" in no_key.json()["message"]

            # Mock /models 404 -> automatic /v1/models fallback + suggested_type tagging
            monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
            ok_resp = await client.post(
                "/api/v1/settings/llm/models",
                json={
                    "target": "primary",
                    "base_url": "https://gateway.example.com",
                    "api_key": "sk-demo-key",
                },
            )
            assert ok_resp.status_code == 200
            body = ok_resp.json()
            assert body["ok"] is True
            assert body["count"] == 3
            assert called_urls == [
                "https://gateway.example.com/models",
                "https://gateway.example.com/v1/models",
            ]
            by_id = {m["id"]: m for m in body["models"]}
            assert by_id["deepseek-chat"]["suggested_type"] == "text"
            assert by_id["gpt-4o"]["suggested_type"] == "vision"
            assert by_id["qwen2.5-vl-72b"]["suggested_type"] == "vision"


@pytest.mark.asyncio
async def test_settings_probe_prevents_key_exfiltration_and_ssrf(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved_secret = "sk-saved-primary-secret-1234"
    monkeypatch.setattr(settings, "primary_llm_base_url", "https://api.deepseek.com")
    monkeypatch.setattr(settings, "primary_llm_api_key", saved_secret)
    monkeypatch.setattr(ssrf_guard, "_default_resolver", _fake_public_dns)

    outbound_requests: list[tuple[str, str]] = []
    orig_get = httpx.AsyncClient.get
    orig_post = httpx.AsyncClient.post

    async def fail_if_outbound_get(self, url: str, *args, **kwargs):  # type: ignore[no-untyped-def]
        if str(url).startswith(("http://", "https://")) and not str(url).startswith("http://testserver"):
            outbound_requests.append(("GET", str(url)))
            raise AssertionError(f"Unexpected outbound GET to {url}")
        return await orig_get(self, url, *args, **kwargs)

    async def fail_if_outbound_post(self, url: str, *args, **kwargs):  # type: ignore[no-untyped-def]
        if str(url).startswith(("http://", "https://")) and not str(url).startswith("http://testserver"):
            outbound_requests.append(("POST", str(url)))
            raise AssertionError(f"Unexpected outbound POST to {url}")
        return await orig_post(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "get", fail_if_outbound_get)
    monkeypatch.setattr(httpx.AsyncClient, "post", fail_if_outbound_post)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. Cross-host base_url must NOT forward saved primary key
            cross_models = await client.post(
                "/api/v1/settings/llm/models",
                json={
                    "target": "primary",
                    "base_url": "https://evil.example.com/v1",
                    "api_key": "",
                },
            )
            assert cross_models.status_code == 200
            assert cross_models.json()["ok"] is False
            assert "安全策略" in cross_models.json()["message"]

            cross_test = await client.post(
                "/api/v1/settings/llm/test",
                json={
                    "target": "primary",
                    "provider": "deepseek",
                    "base_url": "https://evil.example.com/v1",
                    "model": "deepseek-flash",
                    "api_key": "",
                },
            )
            assert cross_test.status_code == 200
            assert cross_test.json()["ok"] is False
            assert "安全策略" in cross_test.json()["message"]

            # 2. ignore_saved_key=True must NOT forward saved key even on matching host
            ign_models = await client.post(
                "/api/v1/settings/llm/models",
                json={
                    "target": "primary",
                    "base_url": "https://api.deepseek.com",
                    "api_key": "",
                    "ignore_saved_key": True,
                },
            )
            assert ign_models.status_code == 200
            assert ign_models.json()["ok"] is False
            assert "安全策略" in ign_models.json()["message"]

            ign_test = await client.post(
                "/api/v1/settings/llm/test",
                json={
                    "target": "primary",
                    "provider": "deepseek",
                    "base_url": "https://api.deepseek.com",
                    "model": "deepseek-flash",
                    "api_key": "",
                    "ignore_saved_key": True,
                },
            )
            assert ign_test.status_code == 200
            assert ign_test.json()["ok"] is False
            assert "安全策略" in ign_test.json()["message"]

            # 3. SSRF targets (e.g. cloud metadata IP) blocked before any outbound request
            ssrf_models = await client.post(
                "/api/v1/settings/llm/models",
                json={
                    "target": "primary",
                    "base_url": "http://169.254.169.254/latest/meta-data",
                    "api_key": "sk-explicit",
                },
            )
            assert ssrf_models.status_code == 200
            assert ssrf_models.json()["ok"] is False
            assert "安全校验" in ssrf_models.json()["message"]

            ssrf_test = await client.post(
                "/api/v1/settings/llm/test",
                json={
                    "target": "primary",
                    "provider": "deepseek",
                    "base_url": "http://169.254.169.254/v1",
                    "model": "deepseek-flash",
                    "api_key": "sk-explicit",
                },
            )
            assert ssrf_test.status_code == 200
            assert ssrf_test.json()["ok"] is False
            assert "安全校验" in ssrf_test.json()["message"]

            # Direct 198.18.x.x IP literal and CGNAT 100.64.0.1 remain blocked
            for blocked_ip_url in ("http://198.18.0.117/v1", "http://100.64.0.1/v1"):
                ip_block = await client.post(
                    "/api/v1/settings/llm/models",
                    json={
                        "target": "primary",
                        "base_url": blocked_ip_url,
                        "api_key": "sk-explicit",
                    },
                )
                assert ip_block.status_code == 200
                assert ip_block.json()["ok"] is False
                assert "安全校验" in ip_block.json()["message"]

    assert outbound_requests == []


@pytest.mark.asyncio
async def test_settings_probe_allows_tun_fake_ip_for_public_domain(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _tun_fake_dns(hostname: str, _port: int) -> list[str]:
        return ["198.18.0.117"]

    monkeypatch.setattr(ssrf_guard, "_default_resolver", _tun_fake_dns)

    orig_get = httpx.AsyncClient.get

    async def fake_get(self, url: str, *args, **kwargs):  # type: ignore[no-untyped-def]
        if str(url).startswith("https://api.deepseek.com"):
            return httpx.Response(
                200,
                json={"data": [{"id": "deepseek-flash", "owned_by": "deepseek"}]},
                request=httpx.Request("GET", url),
            )
        return await orig_get(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            resp = await client.post(
                "/api/v1/settings/llm/models",
                json={
                    "target": "primary",
                    "base_url": "https://api.deepseek.com",
                    "api_key": "sk-tun-test",
                },
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["ok"] is True
            assert body["count"] == 1
            assert body["models"][0]["id"] == "deepseek-flash"
