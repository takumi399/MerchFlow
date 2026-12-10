"""Runtime-configurable LLM settings persisted in DB and hot-applied to settings singleton."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Literal

import httpx
from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.entities import AppSetting, utcnow
from app.schemas.dto import (
    DiscoveredModelDTO,
    FetchModelsRequest,
    FetchModelsResponse,
    LLMSettingsResponse,
    TestLLMConnectionRequest,
    TestLLMConnectionResponse,
    UpdateLLMSettingsRequest,
)
from app.services.ssrf_guard import SSRFBlockedError, validate_url_safe

MANAGED_LLM_FIELDS: tuple[str, ...] = (
    "primary_llm_provider",
    "primary_llm_base_url",
    "primary_llm_api_key",
    "primary_llm_model",
    "primary_fast_model",
    "primary_vision_model",
    "vision_llm_base_url",
    "vision_llm_api_key",
    "fallback_llm_provider",
    "fallback_llm_base_url",
    "fallback_llm_api_key",
    "fallback_llm_model",
    "force_mock_llm",
    "llm_timeout_seconds",
    "max_audit_rounds",
)

# Capture .env/config defaults at import time so reset restores baseline configuration.
_ENV_DEFAULTS: dict[str, Any] = {
    field: getattr(settings, field) for field in MANAGED_LLM_FIELDS
}

_SETTINGS_LOCK = asyncio.Lock()
_SECRET_LEAK_RE = re.compile(r"(?:sk-[A-Za-z0-9_-]{6,}|Bearer\s+\S+)", re.IGNORECASE)


def mask_api_key(key: str) -> str:
    """Return a non-reversible masked representation of an API key."""
    stripped = (key or "").strip()
    if not stripped:
        return ""
    if len(stripped) <= 8:
        return "••••"
    return f"{stripped[:4]}••••{stripped[-4:]}"


def _coerce_setting_value(field: str, raw_value: str) -> Any:
    if field == "force_mock_llm":
        return raw_value.strip().lower() in {"1", "true", "yes", "on"}
    if field == "llm_timeout_seconds":
        return float(raw_value)
    if field == "max_audit_rounds":
        return int(raw_value)
    return raw_value


def _serialize_setting_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


async def load_persisted_settings(session: AsyncSession) -> None:
    """Load persisted overrides from app_settings and apply them to runtime settings."""
    stmt = select(AppSetting).where(AppSetting.key.in_(MANAGED_LLM_FIELDS))
    rows = (await session.execute(stmt)).scalars().all()
    for row in rows:
        if row.key not in MANAGED_LLM_FIELDS:
            continue
        try:
            coerced = _coerce_setting_value(row.key, row.value)
        except (TypeError, ValueError):
            continue
        setattr(settings, row.key, coerced)


def get_llm_settings_response() -> LLMSettingsResponse:
    """Build safe masked settings DTO from the active settings singleton."""
    primary_key = settings.primary_llm_api_key.strip()
    vision_key = settings.vision_llm_api_key.strip()
    fallback_key = settings.fallback_llm_api_key.strip()
    has_real_key = bool(primary_key or fallback_key)
    effective_mode = "mock" if (settings.force_mock_llm or not has_real_key) else "live"

    return LLMSettingsResponse(
        primary_llm_provider=settings.primary_llm_provider,
        primary_llm_base_url=settings.primary_llm_base_url,
        primary_llm_model=settings.primary_llm_model,
        primary_fast_model=settings.primary_fast_model,
        primary_vision_model=settings.primary_vision_model,
        primary_api_key_configured=bool(primary_key),
        primary_api_key_masked=mask_api_key(primary_key),
        vision_llm_base_url=settings.vision_llm_base_url,
        vision_api_key_configured=bool(vision_key),
        vision_api_key_masked=mask_api_key(vision_key),
        fallback_llm_provider=settings.fallback_llm_provider,
        fallback_llm_base_url=settings.fallback_llm_base_url,
        fallback_llm_model=settings.fallback_llm_model,
        fallback_api_key_configured=bool(fallback_key),
        fallback_api_key_masked=mask_api_key(fallback_key),
        force_mock_llm=bool(settings.force_mock_llm),
        llm_timeout_seconds=float(settings.llm_timeout_seconds),
        max_audit_rounds=int(settings.max_audit_rounds),
        effective_mode=effective_mode,
    )


async def _upsert_settings(session: AsyncSession, updates: dict[str, Any]) -> None:
    if not updates:
        return
    now = utcnow()
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "sqlite"

    rows = [
        {"key": key, "value": _serialize_setting_value(val), "updated_at": now}
        for key, val in updates.items()
    ]
    if dialect_name == "postgresql":
        stmt = pg_insert(AppSetting).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[AppSetting.key],
            set_={"value": stmt.excluded.value, "updated_at": stmt.excluded.updated_at},
        )
        await session.execute(stmt)
        return
    if dialect_name == "sqlite":
        stmt = sqlite_insert(AppSetting).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[AppSetting.key],
            set_={"value": stmt.excluded.value, "updated_at": stmt.excluded.updated_at},
        )
        await session.execute(stmt)
        return

    existing = (
        await session.execute(select(AppSetting).where(AppSetting.key.in_(updates.keys())))
    ).scalars().all()
    existing_map = {row.key: row for row in existing}

    for key, val in updates.items():
        serialized = _serialize_setting_value(val)
        if key in existing_map:
            existing_map[key].value = serialized
        else:
            session.add(AppSetting(key=key, value=serialized))


async def update_llm_settings(
    session: AsyncSession, payload: UpdateLLMSettingsRequest
) -> LLMSettingsResponse:
    """Validate URLs, then atomically persist runtime updates and apply them in-memory."""
    updates: dict[str, Any] = {}

    str_fields = (
        "primary_llm_provider",
        "primary_llm_base_url",
        "primary_llm_model",
        "primary_fast_model",
        "primary_vision_model",
        "fallback_llm_provider",
        "fallback_llm_model",
    )
    for field in str_fields:
        val = getattr(payload, field)
        if val is not None:
            cleaned = val.strip()
            if cleaned:
                updates[field] = cleaned

    if payload.vision_llm_base_url is not None:
        updates["vision_llm_base_url"] = payload.vision_llm_base_url.strip()

    if payload.fallback_llm_base_url is not None:
        updates["fallback_llm_base_url"] = payload.fallback_llm_base_url.strip()

    if payload.clear_primary_api_key:
        updates["primary_llm_api_key"] = ""
    elif payload.primary_llm_api_key is not None and payload.primary_llm_api_key.strip():
        updates["primary_llm_api_key"] = payload.primary_llm_api_key.strip()

    if payload.clear_vision_api_key:
        updates["vision_llm_api_key"] = ""
    elif payload.vision_llm_api_key is not None and payload.vision_llm_api_key.strip():
        updates["vision_llm_api_key"] = payload.vision_llm_api_key.strip()

    if payload.clear_fallback_api_key:
        updates["fallback_llm_api_key"] = ""
    elif payload.fallback_llm_api_key is not None and payload.fallback_llm_api_key.strip():
        updates["fallback_llm_api_key"] = payload.fallback_llm_api_key.strip()

    if payload.force_mock_llm is not None:
        updates["force_mock_llm"] = bool(payload.force_mock_llm)

    if payload.llm_timeout_seconds is not None:
        updates["llm_timeout_seconds"] = float(payload.llm_timeout_seconds)

    if payload.max_audit_rounds is not None:
        updates["max_audit_rounds"] = int(payload.max_audit_rounds)

    for url_field in (
        "primary_llm_base_url",
        "fallback_llm_base_url",
        "vision_llm_base_url",
    ):
        raw_url = updates.get(url_field)
        if isinstance(raw_url, str) and raw_url:
            try:
                updates[url_field] = await validate_url_safe(
                    raw_url, allow_tun_fake_ip=True
                )
            except SSRFBlockedError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"{url_field} 未通过安全校验（{exc}）",
                ) from exc

    async with _SETTINGS_LOCK:
        await _upsert_settings(session, updates)
        await session.commit()

        for field, val in updates.items():
            setattr(settings, field, val)

        return get_llm_settings_response()


async def reset_llm_settings(session: AsyncSession) -> LLMSettingsResponse:
    """Clear persisted overrides and restore environment defaults under lock."""
    async with _SETTINGS_LOCK:
        await session.execute(
            delete(AppSetting).where(AppSetting.key.in_(MANAGED_LLM_FIELDS))
        )
        await session.commit()

        for field, default_val in _ENV_DEFAULTS.items():
            setattr(settings, field, default_val)

        return get_llm_settings_response()


_POLICY_NO_SAVED_KEY_MSG = (
    "未提供 API Key（安全策略：自定义或已清除的接口地址不会自动发送服务端已保存密钥，请先填写 API Key）"
)


def _saved_base_url_for_target(target: str) -> str:
    if target == "vision":
        return (
            settings.vision_llm_base_url.strip()
            or settings.primary_llm_base_url.strip()
        ).rstrip("/")
    if target == "fallback":
        return settings.fallback_llm_base_url.strip().rstrip("/")
    return settings.primary_llm_base_url.strip().rstrip("/")


def _resolve_target_api_key(
    target: str,
    base_url: str,
    explicit_key: str | None,
    ignore_saved_key: bool = False,
) -> tuple[str, str | None]:
    raw_key = (explicit_key or "").strip()
    if raw_key:
        return raw_key, None
    if ignore_saved_key:
        return "", _POLICY_NO_SAVED_KEY_MSG

    saved_base = _saved_base_url_for_target(target)
    req_base = base_url.strip().rstrip("/")
    if not saved_base or req_base != saved_base:
        return "", _POLICY_NO_SAVED_KEY_MSG

    if target == "vision":
        stored = (
            settings.vision_llm_api_key.strip()
            or settings.primary_llm_api_key.strip()
        )
    elif target == "fallback":
        stored = settings.fallback_llm_api_key.strip()
    else:
        stored = settings.primary_llm_api_key.strip()
    return stored, None


_VISION_MODEL_HINTS = (
    "vision",
    "-vl",
    "_vl",
    "vl-",
    "4o",
    "gemini",
    "claude-3",
    "claude-4",
    "flash",
    "pixtral",
    "llava",
    "qvq",
    "omni",
    "multimodal",
    "glm-4v",
    "internvl",
    "minicpm-v",
    "grok-2-vision",
)


def _infer_model_type(model_id: str) -> Literal["vision", "text"]:
    lower = (model_id or "").lower()
    if any(hint in lower for hint in _VISION_MODEL_HINTS):
        return "vision"
    return "text"


def _parse_models_payload(data: Any) -> list[DiscoveredModelDTO]:
    items: list[Any] = []
    if isinstance(data, dict):
        if isinstance(data.get("data"), list):
            items = data["data"]
        elif isinstance(data.get("models"), list):
            items = data["models"]
    elif isinstance(data, list):
        items = data

    seen: set[str] = set()
    parsed: list[DiscoveredModelDTO] = []
    for item in items:
        model_id = ""
        owned_by = ""
        if isinstance(item, str):
            model_id = item.strip()
        elif isinstance(item, dict):
            model_id = str(item.get("id") or item.get("name") or "").strip()
            owned_by = str(item.get("owned_by") or "").strip()
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        parsed.append(
            DiscoveredModelDTO(
                id=model_id,
                owned_by=owned_by,
                suggested_type=_infer_model_type(model_id),
            )
        )

    parsed.sort(key=lambda m: m.id.lower())
    return parsed[:500]


async def fetch_available_models(
    payload: FetchModelsRequest,
) -> FetchModelsResponse:
    """Fetch available models from an OpenAI-compatible GET /models endpoint."""
    try:
        safe_base_url = await validate_url_safe(
            payload.base_url, allow_tun_fake_ip=True
        )
    except SSRFBlockedError as exc:
        return FetchModelsResponse(
            ok=False,
            models=[],
            count=0,
            latency_ms=0,
            message=f"接口地址未通过安全校验（{exc}）",
        )

    raw_key, policy_err = _resolve_target_api_key(
        payload.target,
        safe_base_url,
        payload.api_key,
        ignore_saved_key=payload.ignore_saved_key,
    )
    if not raw_key:
        return FetchModelsResponse(
            ok=False,
            models=[],
            count=0,
            latency_ms=0,
            message=policy_err or "未配置 API Key，请先填写后再获取模型列表",
        )

    base = safe_base_url.rstrip("/")
    candidate_urls = [f"{base}/models"]
    if not base.endswith("/v1"):
        candidate_urls.append(f"{base}/v1/models")

    headers = {"Authorization": f"Bearer {raw_key}"}
    t0 = time.perf_counter()
    try:
        resp: httpx.Response | None = None
        async with httpx.AsyncClient(
            timeout=15.0, follow_redirects=False
        ) as client:
            for idx, candidate in enumerate(candidate_urls):
                resp = await client.get(candidate, headers=headers)
                if resp.status_code == 404 and idx + 1 < len(candidate_urls):
                    continue
                break

        assert resp is not None
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

        if resp.status_code == 200:
            try:
                raw_json = resp.json()
            except ValueError:
                return FetchModelsResponse(
                    ok=False,
                    latency_ms=latency_ms,
                    message="接口返回非 JSON 格式，无法解析模型列表（可直接在下方手动输入模型名）",
                )
            models = _parse_models_payload(raw_json)
            if not models:
                return FetchModelsResponse(
                    ok=False,
                    latency_ms=latency_ms,
                    message="接口返回为空，未发现可用模型（可直接在下方手动输入自定义模型名）",
                )
            return FetchModelsResponse(
                ok=True,
                models=models,
                count=len(models),
                latency_ms=latency_ms,
                message=f"成功拉取 {len(models)} 个可用模型",
            )
        if resp.status_code in {401, 403}:
            return FetchModelsResponse(
                ok=False,
                latency_ms=latency_ms,
                message=f"鉴权失败（HTTP {resp.status_code}），请检查 API Key 是否有效",
            )
        if resp.status_code == 404:
            return FetchModelsResponse(
                ok=False,
                latency_ms=latency_ms,
                message="该接口未暴露 /models 列表（HTTP 404），可直接在下方手动输入自定义模型名",
            )
        return FetchModelsResponse(
            ok=False,
            latency_ms=latency_ms,
            message=f"获取模型列表失败（HTTP {resp.status_code}），可直接在下方手动输入模型名",
        )
    except httpx.TimeoutException:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return FetchModelsResponse(
            ok=False,
            latency_ms=latency_ms,
            message="请求超时（>15s），请检查网络或代理设置",
        )
    except httpx.RequestError as exc:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return FetchModelsResponse(
            ok=False,
            latency_ms=latency_ms,
            message=f"网络请求失败：{type(exc).__name__}",
        )


def _extract_upstream_error_detail(
    resp: httpx.Response, secret_key: str = ""
) -> str:
    """Extract, sanitize (never leaking API keys), and truncate upstream error detail."""
    try:
        data = resp.json()
    except ValueError:
        return ""

    raw_msg = ""
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            raw_msg = str(err.get("message") or err.get("msg") or "")
        elif isinstance(err, str):
            raw_msg = err
        else:
            raw_msg = str(data.get("message") or data.get("detail") or "")

    cleaned = " ".join(raw_msg.split()).strip()
    if not cleaned:
        return ""
    if secret_key and secret_key in cleaned:
        cleaned = cleaned.replace(secret_key, "***")
    cleaned = _SECRET_LEAK_RE.sub("***", cleaned)
    if len(cleaned) > 120:
        cleaned = cleaned[:117] + "..."
    return cleaned


async def test_llm_connection(
    payload: TestLLMConnectionRequest,
) -> TestLLMConnectionResponse:
    """Probe an OpenAI-compatible /chat/completions endpoint with a minimal completion."""
    try:
        safe_base_url = await validate_url_safe(
            payload.base_url, allow_tun_fake_ip=True
        )
    except SSRFBlockedError as exc:
        return TestLLMConnectionResponse(
            ok=False,
            provider=payload.provider,
            model=payload.model,
            latency_ms=0,
            message=f"接口地址未通过安全校验（{exc}）",
        )

    raw_key, policy_err = _resolve_target_api_key(
        payload.target,
        safe_base_url,
        payload.api_key,
        ignore_saved_key=payload.ignore_saved_key,
    )

    if not raw_key:
        return TestLLMConnectionResponse(
            ok=False,
            provider=payload.provider,
            model=payload.model,
            latency_ms=0,
            message=policy_err or "未配置 API Key，请先填写或保存后再测试",
        )

    url = safe_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {raw_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": payload.model,
        "max_tokens": 16,
        "temperature": 0,
        "messages": [{"role": "user", "content": "Reply with OK"}],
    }

    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=15.0, follow_redirects=False
        ) as client:
            resp = await client.post(url, headers=headers, json=body)
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

        if resp.status_code == 200:
            return TestLLMConnectionResponse(
                ok=True,
                provider=payload.provider,
                model=payload.model,
                latency_ms=latency_ms,
                message="连接成功，模型响应正常",
            )
        detail = _extract_upstream_error_detail(resp, secret_key=raw_key)
        suffix = f"：{detail}" if detail else ""
        if resp.status_code in {401, 403}:
            return TestLLMConnectionResponse(
                ok=False,
                provider=payload.provider,
                model=payload.model,
                latency_ms=latency_ms,
                message=f"鉴权失败（HTTP {resp.status_code}），请检查 API Key 是否有效{suffix}",
            )
        if resp.status_code == 404:
            return TestLLMConnectionResponse(
                ok=False,
                provider=payload.provider,
                model=payload.model,
                latency_ms=latency_ms,
                message=f"接口或模型不存在（HTTP 404），请核对 Base URL 与模型名称「{payload.model}」{suffix}",
            )
        if resp.status_code == 429:
            return TestLLMConnectionResponse(
                ok=False,
                provider=payload.provider,
                model=payload.model,
                latency_ms=latency_ms,
                message=f"触发限流或额度不足（HTTP 429），请稍后重试{suffix}",
            )
        return TestLLMConnectionResponse(
            ok=False,
            provider=payload.provider,
            model=payload.model,
            latency_ms=latency_ms,
            message=f"服务返回异常状态（HTTP {resp.status_code}），请检查接口地址与参数{suffix}",
        )
    except httpx.TimeoutException:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return TestLLMConnectionResponse(
            ok=False,
            provider=payload.provider,
            model=payload.model,
            latency_ms=latency_ms,
            message="连接超时（>15s），请检查网络或代理设置",
        )
    except httpx.RequestError as exc:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return TestLLMConnectionResponse(
            ok=False,
            provider=payload.provider,
            model=payload.model,
            latency_ms=latency_ms,
            message=f"网络请求失败：{type(exc).__name__}",
        )
