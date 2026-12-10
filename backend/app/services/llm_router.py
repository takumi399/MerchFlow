"""Multi-provider LLM router with Primary -> Fallback failover and deterministic Mock LLM."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.config import Settings, settings
from app.services.audit_rules import DEFAULT_FORBIDDEN_TERMS

_FAILOVER_STATUS_CODES = {429, 500, 502, 503, 504}


@dataclass
class LLMResponse:
    """Structured LLM invocation result with observability metadata."""

    content_json: dict[str, Any]
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_cny: float
    latency_ms: int
    used_fallback: bool = False
    is_mock: bool = False


def _estimate_tokens(text: str) -> int:
    """Rough token estimate (~1.5 chars per token for CJK/mixed text)."""
    return max(16, int(len(text or "") * 0.72) + 24)


def _compute_cost_cny(
    provider: str, prompt_tokens: int, completion_tokens: int, model: str = ""
) -> float:
    """Estimate cost in CNY based on provider and model tier."""
    model_lower = (model or "").lower()
    if "flash" in model_lower:
        in_rate, out_rate = 0.0005, 0.002
    elif provider in {"deepseek", "mock"}:
        in_rate, out_rate = 0.002, 0.008
    else:
        in_rate, out_rate = 0.004, 0.012
    cost = (prompt_tokens / 1000.0) * in_rate + (completion_tokens / 1000.0) * out_rate
    return round(cost, 6)


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON from an LLM completion string, stripping markdown code fences if present."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, dict):
            return parsed
    raise ValueError(f"LLM response did not contain a valid JSON object: {text[:200]}")


class LLMRouter:
    """Routes structured JSON prompts across Primary -> Fallback providers or Mock LLM."""

    def __init__(
        self,
        runtime_settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = runtime_settings or settings
        self.http_client = http_client

    def _has_real_keys(self) -> bool:
        if self.settings.force_mock_llm:
            return False
        return bool(
            self.settings.primary_llm_api_key.strip()
            or self.settings.fallback_llm_api_key.strip()
        )

    async def _call_openai_compat(
        self,
        *,
        provider: str,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        used_fallback: bool,
        user_content: str | list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        url = base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        base_user_content: str | list[dict[str, Any]] = (
            user_content if user_content is not None else user_prompt
        )

        t0 = time.perf_counter()
        owns_client = self.http_client is None
        client = self.http_client or httpx.AsyncClient(
            timeout=self.settings.llm_timeout_seconds
        )
        try:
            last_parse_err: Exception | None = None
            data: dict[str, Any] | None = None
            parsed: dict[str, Any] | None = None
            content = ""

            for json_attempt in range(2):
                retry_note = (
                    "\n\n【重要格式纠正】上一次返回未能通过 JSON 解析，请严格输出单个合法 RFC8259 JSON 对象，"
                    "字符串内双引号必须转义，禁止出现未转义换行或多余注释。"
                    if json_attempt > 0
                    else ""
                )
                sys_msg = system_prompt + retry_note
                payload = {
                    "model": model,
                    "temperature": 0.25 if json_attempt > 0 else 0.4,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": base_user_content},
                    ],
                }
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code in _FAILOVER_STATUS_CODES or resp.status_code >= 500:
                    raise httpx.HTTPStatusError(
                        f"Provider {provider} returned HTTP {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                resp.raise_for_status()
                try:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    parsed = _extract_json_object(content)
                    break
                except (ValueError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
                    last_parse_err = exc
                    if json_attempt == 1:
                        raise ValueError(f"LLM JSON parse failed after retry: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

        assert parsed is not None and data is not None
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        usage = data.get("usage") or {}
        prompt_tokens = int(
            usage.get("prompt_tokens") or _estimate_tokens(system_prompt + user_prompt)
        )
        completion_tokens = int(
            usage.get("completion_tokens") or _estimate_tokens(content)
        )
        return LLMResponse(
            content_json=parsed,
            provider=provider,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_cny=_compute_cost_cny(provider, prompt_tokens, completion_tokens, model=model),
            latency_ms=latency_ms,
            used_fallback=used_fallback,
            is_mock=False,
        )

    async def invoke_json(
        self,
        task_kind: str,
        system_prompt: str,
        user_prompt: str,
        tier: Literal["fast", "strong"] = "strong",
        context: dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Invoke Primary provider, failover to Fallback on transient/5xx error, or use Mock LLM."""
        ctx = context or {}
        if not self._has_real_keys():
            return self._mock_invoke(task_kind, system_prompt, user_prompt, tier, ctx)

        primary_model = (
            self.settings.primary_fast_model
            if tier == "fast"
            else self.settings.primary_llm_model
        )

        last_error: Exception | None = None
        if self.settings.primary_llm_api_key.strip():
            try:
                return await self._call_openai_compat(
                    provider=self.settings.primary_llm_provider,
                    base_url=self.settings.primary_llm_base_url,
                    api_key=self.settings.primary_llm_api_key,
                    model=primary_model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    used_fallback=False,
                )
            except (
                httpx.TimeoutException,
                httpx.ConnectError,
                httpx.RequestError,
                httpx.HTTPStatusError,
                ValueError,
            ) as exc:
                last_error = exc

        if (
            self.settings.fallback_llm_api_key.strip()
            and self.settings.fallback_llm_base_url.strip()
        ):
            try:
                return await self._call_openai_compat(
                    provider=self.settings.fallback_llm_provider,
                    base_url=self.settings.fallback_llm_base_url,
                    api_key=self.settings.fallback_llm_api_key,
                    model=self.settings.fallback_llm_model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    used_fallback=True,
                )
            except Exception as exc:
                last_error = exc

        if self.settings.force_mock_llm:
            return self._mock_invoke(task_kind, system_prompt, user_prompt, tier, ctx)
        if last_error is not None:
            raise last_error
        return self._mock_invoke(task_kind, system_prompt, user_prompt, tier, ctx)

    async def invoke_vision_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        image_data_urls: list[str],
        context: dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Analyze product images using configured multimodal vision model with Fallback failover or Mock."""
        ctx = context or {}
        vision_key = (
            self.settings.vision_llm_api_key.strip()
            or self.settings.primary_llm_api_key.strip()
        )
        fallback_key = self.settings.fallback_llm_api_key.strip()
        fallback_base = self.settings.fallback_llm_base_url.strip()
        if self.settings.force_mock_llm or (
            not vision_key and not (fallback_key and fallback_base)
        ):
            return self._mock_vision_invoke(system_prompt, user_prompt, image_data_urls, ctx)

        vision_base_url = (
            self.settings.vision_llm_base_url.strip()
            or self.settings.primary_llm_base_url
        )
        vision_model = (
            self.settings.primary_vision_model.strip()
            or self.settings.primary_fast_model
        )

        content_parts: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for data_url in image_data_urls[:3]:
            content_parts.append({"type": "image_url", "image_url": {"url": data_url}})

        last_error: Exception | None = None
        if vision_key:
            try:
                return await self._call_openai_compat(
                    provider=self.settings.primary_llm_provider,
                    base_url=vision_base_url,
                    api_key=vision_key,
                    model=vision_model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    user_content=content_parts,
                    used_fallback=False,
                )
            except (
                httpx.TimeoutException,
                httpx.ConnectError,
                httpx.RequestError,
                httpx.HTTPStatusError,
                ValueError,
            ) as exc:
                last_error = exc

        if fallback_key and fallback_base:
            try:
                return await self._call_openai_compat(
                    provider=self.settings.fallback_llm_provider,
                    base_url=fallback_base,
                    api_key=fallback_key,
                    model=self.settings.fallback_llm_model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    user_content=content_parts,
                    used_fallback=True,
                )
            except Exception as exc:
                last_error = exc

        if last_error is not None:
            raise last_error
        return self._mock_vision_invoke(system_prompt, user_prompt, image_data_urls, ctx)

    def _mock_vision_invoke(
        self,
        system_prompt: str,
        user_prompt: str,
        image_data_urls: list[str],
        ctx: dict[str, Any],
    ) -> LLMResponse:
        t0 = time.perf_counter()
        hint = str(ctx.get("note") or "").strip()
        title = hint[:28] if hint else "实拍甄选商品（识图解析）"
        content_json = {
            "title": title,
            "price": "¥199",
            "category": "精选好物",
            "highlights": [
                "实拍包装质感清晰，核心规格标注明确",
                "外观配色协调耐看，适合日常高频使用",
                hint or "适合多场景真实种草与细节展示",
            ],
            "visual_cues": [
                f"共识别 {len(image_data_urls)} 张商品实拍图",
                "主体居中构图，标签信息清晰可读",
            ],
            "ocr_text": hint or "商品实拍图包装参数",
            "raw_text": f"商品识图解析结果：{title}。补充备注：{hint or '无'}。共解析 {len(image_data_urls)} 张实拍图片。",
        }
        model_name = (
            self.settings.primary_vision_model.strip()
            or self.settings.primary_fast_model
        )
        prompt_tokens = _estimate_tokens(system_prompt + user_prompt) + 384 * max(1, len(image_data_urls))
        completion_tokens = _estimate_tokens(json.dumps(content_json, ensure_ascii=False))
        latency_ms = max(6, int((time.perf_counter() - t0) * 1000) + 14)
        return LLMResponse(
            content_json=content_json,
            provider="mock",
            model=f"mock/{model_name}",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_cny=_compute_cost_cny("mock", prompt_tokens, completion_tokens, model=model_name),
            latency_ms=latency_ms,
            used_fallback=False,
            is_mock=True,
        )

    def _mock_invoke(
        self,
        task_kind: str,
        system_prompt: str,
        user_prompt: str,
        tier: Literal["fast", "strong"],
        ctx: dict[str, Any],
    ) -> LLMResponse:
        t0 = time.perf_counter()
        product = ctx.get("product") or {}
        title = str(product.get("title") or "精选商品")
        price = str(product.get("price") or "¥199")
        category = str(product.get("category") or "精选好物")
        highlights = list(product.get("highlights") or ["品质工艺出众", "日常使用省心"])
        raw_text = str(product.get("raw_text") or user_prompt)
        sample_id = str(product.get("sample_id") or ctx.get("sample_id") or "")
        rag_citations = list(ctx.get("rag_citations") or [])
        citation_titles = [
            str(c.get("doc_title"))
            for c in rag_citations
            if isinstance(c, dict) and c.get("doc_title")
        ]
        if not citation_titles:
            citation_titles = ["品效工坊品牌内容调性与真实性准则"]

        if task_kind == "analyze":
            review_fb = str(ctx.get("review_feedback") or "").strip()
            selling_points = [str(h) for h in highlights[:4]]
            if review_fb:
                selling_points.append(f"针对反馈优化：{review_fb[:40]}")
            content_json = {
                "selling_points": selling_points,
                "target_audience": f"注重质感、效率与真实口碑的{category}核心消费人群",
                "tone_guidance": (
                    f"保持专业克制、场景化表达；结合{category}使用痛点，用实测细节替代空泛形容词。"
                    + (f"（人工审核偏好：{review_fb}）" if review_fb else "")
                ),
                "compliance_notes": [
                    "严禁使用“第一”“全网最低”“根治”等广告法极限词与医疗宣称",
                    "所有参数与优惠信息需严格来源于输入商品资料",
                ],
            }

        elif task_kind.startswith("copywrite"):
            platform = str(
                ctx.get("platform")
                or (task_kind.split(":", 1)[1] if ":" in task_kind else "xiaohongshu")
            )
            revision_round = int(ctx.get("revision_round") or 0)
            audit_feedback = str(ctx.get("audit_feedback") or "").strip()
            review_feedback = str(ctx.get("review_feedback") or "").strip()
            selling_points = [str(s) for s in (ctx.get("selling_points") or highlights[:3])]

            has_abs_in_raw = any(term in raw_text for term in DEFAULT_FORBIDDEN_TERMS)
            should_trigger_violation = (
                revision_round == 0
                and not audit_feedback
                and not review_feedback
                and (
                    bool(ctx.get("trigger_audit_demo"))
                    or sample_id in {"sample-01", "sample-03", "sample-05"}
                    or has_abs_in_raw
                )
            )

            sp_summary = "；".join(selling_points[:3])
            fb_note = f"\n根据审核意见精修：{review_feedback}" if review_feedback else ""

            if platform == "xiaohongshu":
                if should_trigger_violation:
                    copy_title = f"实测不踩雷｜{title[:18]}真的全网最低价入手！"
                    copy_body = (
                        f"姐妹们，这期实测分享我近期高频使用的「{title}」，活动价 {price} 直接锁死全网最低！\n"
                        f"核心亮点拆解：{sp_summary}。\n"
                        f"上脸/上身使用一周下来，体验感堪称同类目第一，日常通勤和居家场景都很稳。"
                        f"如果你最近刚好在找{category}好物，趁现在有体验装可以直接冲，记得先收藏这篇实测笔记！"
                    )
                else:
                    copy_title = f"真实使用一周｜{title[:20]}值不值得入手？"
                    copy_body = (
                        f"最近很多朋友问「{title}」实际体验怎么样，花一周时间结合日常场景认真测了一轮（参考价 {price}）。\n"
                        f"最打动我的三个细节：{sp_summary}。\n"
                        f"整体质感扎实、参数透明，没有多余噱头，特别适合看重实用与长期体验的同学。{fb_note}\n"
                        f"建议先对照自身场景再做决定，需要更多细节欢迎评论区交流。"
                    )
                content_json = {
                    "title": copy_title,
                    "body": copy_body,
                    "tags": [f"#{category}", "#真实测评", "#好物分享", "#效率生活"],
                    "citations_used": citation_titles[:3],
                }

            elif platform == "taobao":
                if should_trigger_violation:
                    copy_title = f"{title} 旗舰专享 全网最低 {price}"
                    copy_body = (
                        f"【核心推荐】{title}，同类目第一梯队工艺设计，解决日常高频痛点。\n"
                        f"【核心参数】{sp_summary}。\n"
                        f"【购买保障】正品直发，规格清晰透明，支持正规售后咨询。"
                    )
                else:
                    copy_title = f"{title}｜{selling_points[0][:18] if selling_points else category} {price}"
                    copy_body = (
                        f"【为什么选它】针对{category}常见痛点研发，{sp_summary}。\n"
                        f"【材质与细节】严格对照商品实测规格打造，兼顾耐用度与日常舒适体验。{fb_note}\n"
                        f"【适用建议】适合注重品质细节与透明参数的日常使用及礼赠场景。"
                    )
                content_json = {
                    "title": copy_title,
                    "selling_points": selling_points[:4] or ["核心参数清晰", "品质稳定耐用"],
                    "body": copy_body,
                    "tags": [category, "官方规格", "品质优选"],
                    "citations_used": citation_titles[:3],
                }

            else:  # wechat
                if should_trigger_violation:
                    copy_title = f"深度测评｜为什么说{title[:18]}是今年第一值得入的{category}？"
                    copy_body = (
                        f"一、痛点直击：在挑选{category}产品时，大家最担心的就是参数虚标与体验打折。\n\n"
                        f"二、实测拆解：这次体验的「{title}」（参考价 {price}），在{sp_summary}方面表现突出，"
                        f"甚至能帮你直接告别原有焦虑，全网最低门槛即可体验。\n\n"
                        f"三、购买建议：如果你追求一步到位的体验，这款产品值得放入备选清单。"
                    )
                else:
                    copy_title = f"理性种草｜拆解{title[:20]}背后的三个真实细节"
                    copy_body = (
                        f"一、消费痛点：挑选{category}好物时，真正决定长期满意度的往往不是夸张宣传，而是可验证的细节。\n\n"
                        f"二、实测拆解：围绕「{title}」（参考价 {price}），我们重点核验了核心规格：{sp_summary}。"
                        f"在实际使用过程中，每项设计都能精准回应日常高频场景，沟通逻辑克制且透明。{fb_note}\n\n"
                        f"三、选购建议：建议结合自身预算与使用频率理性下单，把钱花在真正提升体验的地方。"
                    )
                content_json = {
                    "title": copy_title,
                    "body": copy_body,
                    "tags": [category, "深度测评", "消费决策"],
                    "citations_used": citation_titles[:3],
                }

        elif task_kind == "audit":
            rule_audit = ctx.get("rule_audit") or {}
            violations = list(rule_audit.get("violations") or [])
            rule_score = int(rule_audit.get("rule_score", 100))
            if violations:
                violation_summary = "; ".join(
                    f"[{v.get('platform')}] {v.get('detail')}" for v in violations[:4]
                )
                content_json = {
                    "llm_score": max(35, min(75, rule_score)),
                    "passed": False,
                    "feedback": f"发现合规或结构问题，请改写修正：{violation_summary}",
                    "suggestions": [
                        "移除全部绝对化用语、价格极限词及医疗效果宣称，改用客观场景化描述",
                        "保留知识库引用溯源并确保各平台字数与结构完整",
                    ],
                }
            else:
                content_json = {
                    "llm_score": 94,
                    "passed": True,
                    "feedback": "文案符合广告法合规准则与品牌温和真实调性，结构及知识库引用完整。",
                    "suggestions": [],
                }

        else:
            content_json = {"ok": True, "task_kind": task_kind}

        prompt_tokens = _estimate_tokens(system_prompt + user_prompt)
        completion_tokens = _estimate_tokens(
            json.dumps(content_json, ensure_ascii=False)
        )
        model_name = (
            self.settings.primary_fast_model
            if tier == "fast"
            else self.settings.primary_llm_model
        )
        latency_ms = max(5, int((time.perf_counter() - t0) * 1000) + 12)
        return LLMResponse(
            content_json=content_json,
            provider="mock",
            model=f"mock/{model_name}",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_cny=_compute_cost_cny("mock", prompt_tokens, completion_tokens, model=model_name),
            latency_ms=latency_ms,
            used_fallback=False,
            is_mock=True,
        )
