"""LangGraph workflow node implementations with observability, caching, and HITL."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from langgraph.types import interrupt
from sqlalchemy import and_, or_, select

import app.db.session as db_session
from app.services.upload_service import load_uploaded_images_as_data_urls
from app.config import settings
from app.events.event_bus import emit_task_event
from app.graph.state import WorkflowState
from app.models.entities import Task, TaskExport, TaskNodeRun, utcnow
from app.services.audit_rules import DEFAULT_FORBIDDEN_TERMS, run_rule_audit
from app.services.cache_service import (
    compute_cache_key,
    get_cached_output,
    save_cached_output,
)
from app.services.export_service import export_task_artifacts
from app.services.ingest_service import ingest_product
from app.services.llm_router import LLMRouter
from app.services.rag_service import get_kb_version, search_knowledge

_PLATFORM_INSTRUCTIONS: dict[str, str] = {
    "xiaohongshu": (
        "小红书种草笔记风格：标题 <= 25 字有网感但禁止绝对化极限词；正文 150-400 字，"
        "分段清晰带真实使用细节；输出 tags 数组（至少 3 个 #标签）和 citations_used 数组。"
    ),
    "taobao": (
        "淘宝/天猫商详风格：标题清晰包含品名+核心材质/参数+场景；输出结构化 selling_points 数组（3-5条），"
        "body 分模块说明痛点、技术拆解与售后保障，输出 tags 和 citations_used 数组。"
    ),
    "wechat": (
        "微信公众号深度图文风格：标题兼具理性价值与阅读吸引力；正文 300-600 字分一/二/三小节，"
        "温和专业、有理有据；输出 tags 和 citations_used 数组。"
    ),
}


_VIRAL_STYLE_GUIDES: dict[str, str] = {
    "balanced": "均衡种草风格：场景痛点 + 实测参数 + 温和推荐，兼顾转化与真实感。",
    "contrast_hook": "痛点反差爆款风格：前20字制造强共鸣痛点或反差悬念（严禁极限词），中段快节奏拆解硬核细节，结尾强互动提问。",
    "authentic_review": "真实测评风格：第一视角周期体验，客观交代适用人群与局限性，以透明数据建立信任。",
    "emotional_story": "情绪故事共鸣风格：从日常高频生活瞬间切入，突出产品带来的情绪价值与松弛感。",
    "minimal_luxury": "极简高奢质感风格：短句留白、克制高级，强调材质工艺、研发细节与审美品味。",
}


def _snapshot_state(state: WorkflowState, **overrides: Any) -> dict[str, Any]:
    """Create a JSON-safe snapshot of WorkflowState for Task.final_state_json."""
    merged = {**dict(state), **overrides}
    return {
        "task_id": merged.get("task_id"),
        "thread_id": merged.get("thread_id"),
        "source_type": merged.get("source_type"),
        "source_url": merged.get("source_url"),
        "sample_id": merged.get("sample_id"),
        "image_urls": merged.get("image_urls") or [],
        "viral_style": merged.get("viral_style") or "balanced",
        "use_cache": merged.get("use_cache", True),
        "product": merged.get("product") or {},
        "kb_version": merged.get("kb_version") or "",
        "rag_citations": merged.get("rag_citations") or [],
        "selling_points": merged.get("selling_points") or [],
        "target_audience": merged.get("target_audience") or "",
        "tone_guidance": merged.get("tone_guidance") or "",
        "compliance_notes": merged.get("compliance_notes") or [],
        "target_platforms": merged.get("target_platforms") or [],
        "all_platforms": merged.get("all_platforms") or [],
        "copies": merged.get("copies") or {},
        "audit_passed": merged.get("audit_passed"),
        "audit_score": merged.get("audit_score", 0),
        "audit_violations": merged.get("audit_violations") or [],
        "audit_feedback": merged.get("audit_feedback") or "",
        "revision_round": merged.get("revision_round", 0),
        "audit_round": merged.get("audit_round", 0),
        "review_action": merged.get("review_action") or "",
        "review_feedback": merged.get("review_feedback") or "",
        "export_paths": merged.get("export_paths") or {},
    }


async def _emit_node_started(
    task_id: str,
    run_seq: int,
    node_name: str,
    *,
    branch_key: str | None = None,
    revision_round: int | None = None,
) -> None:
    async with db_session.async_session_maker() as session:
        task = await session.get(Task, task_id)
        if task is not None:
            task.status = "RUNNING"
            task.current_node = node_name
            if revision_round is not None:
                task.revision_round = max(int(task.revision_round or 0), revision_round)
            task.updated_at = utcnow()
        effective_round = (
            revision_round
            if revision_round is not None
            else (int(task.revision_round or 0) if task is not None else 0)
        )
        await emit_task_event(
            session,
            task_id,
            "node_started",
            {
                "task_id": task_id,
                "run_seq": run_seq,
                "node_name": node_name,
                "branch_key": branch_key,
                "revision_round": effective_round,
            },
        )


async def _record_node_failure(
    task_id: str,
    run_seq: int,
    node_name: str,
    exc: Exception,
    *,
    branch_key: str | None = None,
    attempt: int = 1,
    latency_ms: int = 0,
) -> None:
    async with db_session.async_session_maker() as session:
        run = TaskNodeRun(
            task_id=task_id,
            run_seq=run_seq,
            node_name=node_name,
            branch_key=branch_key,
            attempt=attempt,
            status="FAILED",
            latency_ms=latency_ms,
            error_message=str(exc),
        )
        session.add(run)
        task = await session.get(Task, task_id)
        if task is not None:
            task.status = "FAILED"
            task.current_node = node_name
            task.error_message = str(exc)
            task.updated_at = utcnow()
        await emit_task_event(
            session,
            task_id,
            "task_failed",
            {
                "task_id": task_id,
                "node_name": node_name,
                "branch_key": branch_key,
                "error": str(exc),
            },
        )


class WorkflowNodes:
    """Container binding an LLMRouter to LangGraph async node callables."""

    def __init__(self, llm_router: LLMRouter | None = None) -> None:
        self.llm_router = llm_router or LLMRouter()

    async def ingest(self, state: WorkflowState) -> dict[str, Any]:
        task_id = state["task_id"]
        run_seq = int(state.get("run_seq") or 0) + 1
        t0 = time.perf_counter()
        await _emit_node_started(task_id, run_seq, "ingest")

        try:
            prompt_tokens = 0
            completion_tokens = 0
            cost_cny = 0.0
            provider: str | None = None
            model: str | None = None
            fallback_used = False

            if state.get("source_type") == "image":
                image_urls = list(state.get("image_urls") or [])
                if not image_urls:
                    raise ValueError("image_urls is required when source_type='image'")
                data_urls = load_uploaded_images_as_data_urls(image_urls)
                note = str(state.get("raw_text") or "").strip()
                vision_sys = (
                    "你是电商商品视觉解析与OCR专家。请仔细观察用户上传的商品图片（可能含包装正面、成分表、参数图），"
                    "结合用户补充备注，提取客观准确的商品信息并严格返回单个 JSON 对象："
                    '{"title": "商品名称(25字内)", "price": "价格如¥199或价格待定", '
                    '"category": "所属类目如美妆护肤/数码影音/家居办公/食品饮品/服饰配饰/精选好物", '
                    '"highlights": ["可见核心卖点1", "可见卖点2", "材质或工艺特点3"], '
                    '"visual_cues": ["图片外观配色、包装形态、构图与使用场景观察"], '
                    '"ocr_text": "图片中可读到的关键品牌/规格/成分文字", '
                    '"raw_text": "整合视觉识别与补充说明的完整商品描述(80-200字)"}。'
                    "不要编造图片和备注中完全不存在的夸张功效。"
                )
                vision_user = (
                    f"共上传 {len(data_urls)} 张商品图，请提取商品档案 JSON。"
                    + (f"\n用户补充备注（价格/促销/卖点）：{note}" if note else "")
                )
                v_resp = await self.llm_router.invoke_vision_json(
                    system_prompt=vision_sys,
                    user_prompt=vision_user,
                    image_data_urls=data_urls,
                    context={"note": note},
                )
                v_data = dict(v_resp.content_json or {})
                product = {
                    "title": str(v_data.get("title") or (note[:28] if note else "商品识图解析")),
                    "price": str(v_data.get("price") or "价格待定"),
                    "category": str(v_data.get("category") or "精选好物"),
                    "highlights": [
                        str(h) for h in (v_data.get("highlights") or ["实拍质感清晰"])
                    ][:5],
                    "visual_cues": [
                        str(c) for c in (v_data.get("visual_cues") or [])
                    ],
                    "ocr_text": str(v_data.get("ocr_text") or ""),
                    "raw_text": str(v_data.get("raw_text") or note or "商品实拍图片解析"),
                    "source_url": None,
                    "sample_id": None,
                    "image_urls": image_urls,
                }
                prompt_tokens = v_resp.prompt_tokens
                completion_tokens = v_resp.completion_tokens
                cost_cny = v_resp.cost_cny
                provider = v_resp.provider
                model = v_resp.model
                fallback_used = v_resp.used_fallback
            else:
                product = await ingest_product(
                    source_type=state["source_type"],
                    source_url=state.get("source_url"),
                    raw_text=state.get("raw_text"),
                    sample_id=state.get("sample_id"),
                )

            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            snapshot = _snapshot_state(state, product=product)

            async with db_session.async_session_maker() as session:
                task = await session.get(Task, task_id)
                if task is not None:
                    if (
                        task.title
                        in {
                            "",
                            "网页抓取任务",
                            "文本分析任务",
                            "商品识图爆款任务",
                            "未命名商品",
                        }
                        or task.title.startswith("网页抓取 · ")
                    ):
                        extracted_title = str(product.get("title") or "").strip()
                        if extracted_title and extracted_title != "未命名商品":
                            task.title = extracted_title[:255]
                    task.current_node = "ingest"
                    task.total_prompt_tokens = (task.total_prompt_tokens or 0) + prompt_tokens
                    task.total_completion_tokens = (
                        task.total_completion_tokens or 0
                    ) + completion_tokens
                    task.total_cost_cny = round(
                        (task.total_cost_cny or 0.0) + cost_cny, 6
                    )
                    task.final_state_json = snapshot
                    task.updated_at = utcnow()
                run = TaskNodeRun(
                    task_id=task_id,
                    run_seq=run_seq,
                    node_name="ingest",
                    status="COMPLETED",
                    provider=provider,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cost_cny=cost_cny,
                    latency_ms=latency_ms,
                    output_json={**product, "fallback_used": fallback_used},
                )
                session.add(run)
                await emit_task_event(
                    session,
                    task_id,
                    "node_completed",
                    {
                        "task_id": task_id,
                        "run_seq": run_seq,
                        "node_name": "ingest",
                        "status": "COMPLETED",
                        "provider": provider,
                        "model": model,
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "cost_cny": cost_cny,
                        "latency_ms": latency_ms,
                        "title": product.get("title"),
                    },
                )
            return {"product": product, "run_seq": run_seq}
        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            await _record_node_failure(
                task_id, run_seq, "ingest", exc, latency_ms=latency_ms
            )
            raise

    async def rag_retrieve(self, state: WorkflowState) -> dict[str, Any]:
        task_id = state["task_id"]
        run_seq = int(state.get("run_seq") or 0) + 1
        t0 = time.perf_counter()
        await _emit_node_started(task_id, run_seq, "rag_retrieve")

        try:
            product = state.get("product") or {}
            query = " ".join(
                part
                for part in [
                    str(product.get("title") or ""),
                    str(product.get("category") or ""),
                    " ".join(str(h) for h in product.get("highlights") or []),
                    str(product.get("raw_text") or "")[:300],
                ]
                if part
            )

            async with db_session.async_session_maker() as session:
                kb_version = await get_kb_version(session)
                general_matches = await search_knowledge(session, query=query, top_k=5)
                rule_matches = await search_knowledge(
                    session,
                    query=f"{product.get('category', '')} 广告法 禁用词 极限词",
                    top_k=2,
                    categories=["forbidden_rule"],
                )
                seen_ids: set[str] = set()
                merged = []
                for m in [*general_matches, *rule_matches]:
                    if m.chunk_id not in seen_ids:
                        seen_ids.add(m.chunk_id)
                        merged.append(m)
                merged.sort(key=lambda item: item.score, reverse=True)
                rag_citations = [m.model_dump() for m in merged[:6]]

                latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
                out_payload = {
                    "kb_version": kb_version,
                    "citations_count": len(rag_citations),
                    "citations": rag_citations,
                }
                task = await session.get(Task, task_id)
                if task is not None:
                    task.current_node = "rag_retrieve"
                    task.final_state_json = _snapshot_state(
                        state, kb_version=kb_version, rag_citations=rag_citations
                    )
                    task.updated_at = utcnow()
                session.add(
                    TaskNodeRun(
                        task_id=task_id,
                        run_seq=run_seq,
                        node_name="rag_retrieve",
                        status="COMPLETED",
                        latency_ms=latency_ms,
                        output_json=out_payload,
                    )
                )
                await emit_task_event(
                    session,
                    task_id,
                    "node_completed",
                    {
                        "task_id": task_id,
                        "run_seq": run_seq,
                        "node_name": "rag_retrieve",
                        "status": "COMPLETED",
                        "latency_ms": latency_ms,
                        "kb_version": kb_version,
                        "citations_count": len(rag_citations),
                    },
                )
            return {
                "kb_version": kb_version,
                "rag_citations": rag_citations,
                "run_seq": run_seq,
            }
        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            await _record_node_failure(
                task_id, run_seq, "rag_retrieve", exc, latency_ms=latency_ms
            )
            raise

    async def analyze(self, state: WorkflowState) -> dict[str, Any]:
        task_id = state["task_id"]
        run_seq = int(state.get("run_seq") or 0) + 1
        t0 = time.perf_counter()
        await _emit_node_started(task_id, run_seq, "analyze")

        try:
            product = state.get("product") or {}
            kb_version = str(state.get("kb_version") or "")
            rag_citations = list(state.get("rag_citations") or [])
            use_cache = bool(state.get("use_cache", True))
            review_feedback = str(state.get("review_feedback") or "").strip()
            viral_style = str(state.get("viral_style") or "balanced")
            style_guide = _VIRAL_STYLE_GUIDES.get(viral_style, _VIRAL_STYLE_GUIDES["balanced"])

            cache_payload = {
                "product": {
                    "title": product.get("title"),
                    "price": product.get("price"),
                    "category": product.get("category"),
                    "highlights": product.get("highlights"),
                    "raw_text": product.get("raw_text"),
                },
                "rag_doc_ids": [c.get("doc_id") for c in rag_citations],
                "viral_style": viral_style,
                "review_feedback": review_feedback,
                "model": settings.primary_fast_model,
                "mock_mode": bool(settings.force_mock_llm),
            }
            cache_key, input_hash = compute_cache_key(
                "analyze", cache_payload, kb_version, prompt_version="v1"
            )

            async with db_session.async_session_maker() as session:
                if use_cache and not review_feedback:
                    cached = await get_cached_output(session, cache_key)
                    if cached is not None:
                        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
                        saved_delta = int(cached.saved_prompt_tokens or 0) + int(
                            cached.saved_completion_tokens or 0
                        )
                        out_data = dict(cached.output_json or {})
                        task = await session.get(Task, task_id)
                        if task is not None:
                            task.current_node = "analyze"
                            task.saved_tokens = (task.saved_tokens or 0) + saved_delta
                            task.final_state_json = _snapshot_state(
                                state,
                                selling_points=list(out_data.get("selling_points") or []),
                                target_audience=str(out_data.get("target_audience") or ""),
                                tone_guidance=str(out_data.get("tone_guidance") or ""),
                                compliance_notes=list(
                                    out_data.get("compliance_notes") or []
                                ),
                            )
                            task.updated_at = utcnow()
                        session.add(
                            TaskNodeRun(
                                task_id=task_id,
                                run_seq=run_seq,
                                node_name="analyze",
                                status="COMPLETED",
                                cache_hit=True,
                                provider="cache",
                                model="node_cache",
                                prompt_tokens=0,
                                completion_tokens=0,
                                cost_cny=0.0,
                                latency_ms=latency_ms,
                                input_hash=input_hash,
                                output_json={
                                    **out_data,
                                    "saved_tokens": saved_delta,
                                    "cache_key": cache_key,
                                },
                            )
                        )
                        await emit_task_event(
                            session,
                            task_id,
                            "node_cached",
                            {
                                "task_id": task_id,
                                "run_seq": run_seq,
                                "node_name": "analyze",
                                "status": "COMPLETED",
                                "cache_hit": True,
                                "saved_tokens": saved_delta,
                                "latency_ms": latency_ms,
                            },
                        )
                        return {
                            "selling_points": list(out_data.get("selling_points") or []),
                            "target_audience": str(out_data.get("target_audience") or ""),
                            "tone_guidance": str(out_data.get("tone_guidance") or ""),
                            "compliance_notes": list(
                                out_data.get("compliance_notes") or []
                            ),
                            "run_seq": run_seq,
                        }

            system_prompt = (
                "你是电商策略分析专家。请根据商品信息与检索到的品牌规范/违禁词规则，"
                "输出 JSON 对象，包含 selling_points (字符串数组，3-5条), "
                "target_audience (字符串), tone_guidance (字符串), compliance_notes (字符串数组)。"
            )
            rag_summary = "\n".join(
                f"- [{c.get('category')}] {c.get('doc_title')}: {str(c.get('content', ''))[:160]}"
                for c in rag_citations[:5]
            )
            user_prompt = (
                f"商品名称：{product.get('title')}\n"
                f"类目：{product.get('category')} | 价格：{product.get('price')}\n"
                f"爆款风格定位：{style_guide}\n"
                f"原始描述：\n{product.get('raw_text')}\n"
                f"知识库参考：\n{rag_summary}\n"
                + (f"人工修改意见：{review_feedback}\n" if review_feedback else "")
            )

            resp = await self.llm_router.invoke_json(
                task_kind="analyze",
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                tier="fast",
                context={
                    "product": product,
                    "rag_citations": rag_citations,
                    "review_feedback": review_feedback,
                },
            )
            data = resp.content_json or {}
            selling_points = [str(s) for s in (data.get("selling_points") or product.get("highlights") or [])]
            target_audience = str(data.get("target_audience") or "核心大众消费群体")
            tone_guidance = str(data.get("tone_guidance") or "真实克制、场景化表达")
            compliance_notes = [str(n) for n in (data.get("compliance_notes") or [])]

            result_payload = {
                "selling_points": selling_points,
                "target_audience": target_audience,
                "tone_guidance": tone_guidance,
                "compliance_notes": compliance_notes,
            }
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

            async with db_session.async_session_maker() as session:
                if use_cache:
                    await save_cached_output(
                        session,
                        cache_key=cache_key,
                        node_name="analyze",
                        output_json=result_payload,
                        saved_prompt_tokens=resp.prompt_tokens,
                        saved_completion_tokens=resp.completion_tokens,
                    )
                task = await session.get(Task, task_id)
                if task is not None:
                    task.current_node = "analyze"
                    task.total_prompt_tokens = (task.total_prompt_tokens or 0) + resp.prompt_tokens
                    task.total_completion_tokens = (
                        task.total_completion_tokens or 0
                    ) + resp.completion_tokens
                    task.total_cost_cny = round(
                        (task.total_cost_cny or 0.0) + resp.cost_cny, 6
                    )
                    task.final_state_json = _snapshot_state(state, **result_payload)
                    task.updated_at = utcnow()

                session.add(
                    TaskNodeRun(
                        task_id=task_id,
                        run_seq=run_seq,
                        node_name="analyze",
                        status="COMPLETED",
                        cache_hit=False,
                        provider=resp.provider,
                        model=resp.model,
                        prompt_tokens=resp.prompt_tokens,
                        completion_tokens=resp.completion_tokens,
                        cost_cny=resp.cost_cny,
                        latency_ms=latency_ms,
                        input_hash=input_hash,
                        output_json={
                            **result_payload,
                            "fallback_used": resp.used_fallback,
                        },
                    )
                )
                await emit_task_event(
                    session,
                    task_id,
                    "node_completed",
                    {
                        "task_id": task_id,
                        "run_seq": run_seq,
                        "node_name": "analyze",
                        "status": "COMPLETED",
                        "provider": resp.provider,
                        "model": resp.model,
                        "prompt_tokens": resp.prompt_tokens,
                        "completion_tokens": resp.completion_tokens,
                        "cost_cny": resp.cost_cny,
                        "latency_ms": latency_ms,
                        "fallback_used": resp.used_fallback,
                    },
                )
            return {**result_payload, "run_seq": run_seq}
        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            await _record_node_failure(
                task_id, run_seq, "analyze", exc, latency_ms=latency_ms
            )
            raise

    async def copywrite(self, state: WorkflowState) -> dict[str, Any]:
        task_id = state["task_id"]
        is_audit_retry = (state.get("audit_passed") is False) and bool(
            state.get("audit_feedback")
        )
        prev_audit_round = int(
            state["audit_round"]
            if state.get("audit_round") is not None
            else (state.get("revision_round") or 0)
        )
        active_audit_round = prev_audit_round + 1 if is_audit_retry else prev_audit_round
        active_round = (
            int(state.get("revision_round") or 0) + 1
            if is_audit_retry
            else int(state.get("revision_round") or 0)
        )
        target_platforms = list(
            state.get("target_platforms")
            or state.get("all_platforms")
            or ["xiaohongshu", "taobao", "wechat"]
        )
        copies = dict(state.get("copies") or {})
        run_seq = int(state.get("run_seq") or 0)

        product = state.get("product") or {}
        kb_version = str(state.get("kb_version") or "")
        rag_citations = list(state.get("rag_citations") or [])
        selling_points = list(state.get("selling_points") or [])
        target_audience = str(state.get("target_audience") or "")
        tone_guidance = str(state.get("tone_guidance") or "")
        compliance_notes = list(state.get("compliance_notes") or [])
        use_cache = bool(state.get("use_cache", True))
        audit_feedback = str(state.get("audit_feedback") or "").strip()
        review_feedback = str(state.get("review_feedback") or "").strip()
        viral_style = str(state.get("viral_style") or "balanced")
        style_guide = _VIRAL_STYLE_GUIDES.get(viral_style, _VIRAL_STYLE_GUIDES["balanced"])

        # Allocate sequential run_seq IDs and emit node_started upfront before parallel execution
        seq_map: dict[str, int] = {}
        for platform in target_platforms:
            run_seq += 1
            seq_map[platform] = run_seq
            await _emit_node_started(
                task_id,
                run_seq,
                "copywrite",
                branch_key=platform,
                revision_round=active_round,
            )

        async def _generate_single(platform: str) -> dict[str, Any]:
            plat_t0 = time.perf_counter()
            cache_payload = {
                "platform": platform,
                "product_title": product.get("title"),
                "product_raw_text": product.get("raw_text"),
                "selling_points": selling_points,
                "target_audience": target_audience,
                "tone_guidance": tone_guidance,
                "compliance_notes": compliance_notes,
                "rag_doc_ids": [c.get("doc_id") for c in rag_citations],
                "viral_style": viral_style,
                "revision_round": active_audit_round,
                "audit_feedback": audit_feedback,
                "review_feedback": review_feedback,
                "model": settings.primary_llm_model,
                "mock_mode": bool(settings.force_mock_llm),
            }
            cache_key, input_hash = compute_cache_key(
                f"copywrite:{platform}", cache_payload, kb_version, prompt_version="v1"
            )

            if use_cache and not audit_feedback and not review_feedback:
                async with db_session.async_session_maker() as read_session:
                    cached = await get_cached_output(read_session, cache_key)
                    if cached is not None:
                        await read_session.commit()
                        latency_ms = max(1, int((time.perf_counter() - plat_t0) * 1000))
                        saved_delta = int(cached.saved_prompt_tokens or 0) + int(
                            cached.saved_completion_tokens or 0
                        )
                        return {
                            "platform": platform,
                            "cache_hit": True,
                            "cache_key": cache_key,
                            "input_hash": input_hash,
                            "copy_out": dict(cached.output_json or {}),
                            "saved_delta": saved_delta,
                            "latency_ms": latency_ms,
                        }

            platform_guide = _PLATFORM_INSTRUCTIONS.get(
                platform, "输出 title, body, tags, citations_used JSON。"
            )
            extra_taobao_field = (
                '"selling_points": ["核心卖点1", "核心卖点2", ...], '
                if platform == "taobao"
                else ""
            )
            system_prompt = (
                f"你是资深电商全渠道文案主笔，正在为平台 `{platform}` 撰写合规高转化营销文案。\n"
                f"平台要求：{platform_guide}\n"
                f"爆款风格要求：{style_guide}\n"
                "严格遵守中国《广告法》：禁用“第一、顶级、国家级、全网最低、根治、绝对、唯一、100%有效”等极限/医疗词。\n"
                "必须严格返回单个 JSON 对象（不要输出 Markdown 或额外解释），包含键："
                f'{{{extra_taobao_field}"title": "字符串", "body": "字符串", "tags": ["字符串数组"], "citations_used": ["引用文档标题数组"]}}。'
            )
            rag_summary = "\n".join(
                f"- [{c.get('doc_title')}] {str(c.get('content', ''))[:140]}"
                for c in rag_citations[:5]
            )
            user_prompt = (
                f"商品：{product.get('title')}（{product.get('category')} / {product.get('price')}）\n"
                f"核心卖点：{'; '.join(selling_points)}\n"
                f"目标受众：{target_audience}\n"
                f"调性建议：{tone_guidance}\n"
                f"爆款风格：{style_guide}\n"
                f"知识库引用：\n{rag_summary}\n"
                + (f"合规打回意见（务必逐条修正）：{audit_feedback}\n" if audit_feedback else "")
                + (f"人工审核偏好：{review_feedback}\n" if review_feedback else "")
            )

            resp = await self.llm_router.invoke_json(
                task_kind=f"copywrite:{platform}",
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                tier="strong",
                context={
                    "platform": platform,
                    "product": product,
                    "sample_id": state.get("sample_id") or product.get("sample_id"),
                    "selling_points": selling_points,
                    "rag_citations": rag_citations,
                    "viral_style": viral_style,
                    "revision_round": active_audit_round,
                    "audit_feedback": audit_feedback,
                    "review_feedback": review_feedback,
                },
            )
            copy_out = dict(resp.content_json or {})
            copy_out["title"] = str(copy_out.get("title") or product.get("title") or "")
            copy_out["body"] = str(copy_out.get("body") or "")
            raw_tags = copy_out.get("tags")
            if isinstance(raw_tags, list):
                copy_out["tags"] = [str(t).strip() for t in raw_tags if str(t).strip()]
            elif isinstance(raw_tags, str):
                copy_out["tags"] = [t.strip() for t in raw_tags.split(",") if t.strip()]
            else:
                copy_out["tags"] = []
            if not copy_out.get("citations_used"):
                copy_out["citations_used"] = [
                    str(c.get("doc_title"))
                    for c in rag_citations[:3]
                    if c.get("doc_title")
                ] or ["品效工坊品牌内容调性与真实性准则"]

            latency_ms = max(1, int((time.perf_counter() - plat_t0) * 1000))
            return {
                "platform": platform,
                "cache_hit": False,
                "cache_key": cache_key,
                "input_hash": input_hash,
                "copy_out": copy_out,
                "resp": resp,
                "latency_ms": latency_ms,
            }

        raw_results = await asyncio.gather(
            *[_generate_single(p) for p in target_platforms],
            return_exceptions=True,
        )

        # Persist all succeeded platform results sequentially in a single session
        # before recording/raising any branch failure so sibling telemetry is kept.
        succeeded_items = [item for item in raw_results if isinstance(item, dict)]
        failed_branches = [
            (platform, item)
            for platform, item in zip(target_platforms, raw_results)
            if isinstance(item, Exception)
        ]

        if succeeded_items:
            async with db_session.async_session_maker() as session:
                task = await session.get(Task, task_id)
                for item in succeeded_items:
                    platform = item["platform"]
                    plat_seq = seq_map[platform]
                    copy_out = item["copy_out"]
                    copies[platform] = copy_out

                    if item["cache_hit"]:
                        saved_delta = item["saved_delta"]
                        if task is not None:
                            task.current_node = "copywrite"
                            task.revision_round = max(
                                int(task.revision_round or 0), active_round
                            )
                            task.saved_tokens = (task.saved_tokens or 0) + saved_delta
                            task.updated_at = utcnow()
                        session.add(
                            TaskNodeRun(
                                task_id=task_id,
                                run_seq=plat_seq,
                                node_name="copywrite",
                                branch_key=platform,
                                attempt=active_round + 1,
                                status="COMPLETED",
                                cache_hit=True,
                                provider="cache",
                                model="node_cache",
                                prompt_tokens=0,
                                completion_tokens=0,
                                cost_cny=0.0,
                                latency_ms=item["latency_ms"],
                                input_hash=item["input_hash"],
                                output_json={
                                    **copy_out,
                                    "revision_round": active_round,
                                    "saved_tokens": saved_delta,
                                    "cache_key": item["cache_key"],
                                },
                            )
                        )
                        await emit_task_event(
                            session,
                            task_id,
                            "node_cached",
                            {
                                "task_id": task_id,
                                "run_seq": plat_seq,
                                "node_name": "copywrite",
                                "branch_key": platform,
                                "status": "COMPLETED",
                                "cache_hit": True,
                                "saved_tokens": saved_delta,
                                "latency_ms": item["latency_ms"],
                                "revision_round": active_round,
                            },
                        )
                    else:
                        resp = item["resp"]
                        if use_cache:
                            await save_cached_output(
                                session,
                                cache_key=item["cache_key"],
                                node_name=f"copywrite:{platform}",
                                output_json=copy_out,
                                saved_prompt_tokens=resp.prompt_tokens,
                                saved_completion_tokens=resp.completion_tokens,
                            )
                        if task is not None:
                            task.current_node = "copywrite"
                            task.revision_round = max(
                                int(task.revision_round or 0), active_round
                            )
                            task.total_prompt_tokens = (
                                task.total_prompt_tokens or 0
                            ) + resp.prompt_tokens
                            task.total_completion_tokens = (
                                task.total_completion_tokens or 0
                            ) + resp.completion_tokens
                            task.total_cost_cny = round(
                                (task.total_cost_cny or 0.0) + resp.cost_cny, 6
                            )
                            task.updated_at = utcnow()
                        session.add(
                            TaskNodeRun(
                                task_id=task_id,
                                run_seq=plat_seq,
                                node_name="copywrite",
                                branch_key=platform,
                                attempt=active_round + 1,
                                status="COMPLETED",
                                cache_hit=False,
                                provider=resp.provider,
                                model=resp.model,
                                prompt_tokens=resp.prompt_tokens,
                                completion_tokens=resp.completion_tokens,
                                cost_cny=resp.cost_cny,
                                latency_ms=item["latency_ms"],
                                input_hash=item["input_hash"],
                                output_json={
                                    **copy_out,
                                    "revision_round": active_round,
                                    "fallback_used": resp.used_fallback,
                                },
                            )
                        )
                        await emit_task_event(
                            session,
                            task_id,
                            "node_completed",
                            {
                                "task_id": task_id,
                                "run_seq": plat_seq,
                                "node_name": "copywrite",
                                "branch_key": platform,
                                "status": "COMPLETED",
                                "provider": resp.provider,
                                "model": resp.model,
                                "prompt_tokens": resp.prompt_tokens,
                                "completion_tokens": resp.completion_tokens,
                                "cost_cny": resp.cost_cny,
                                "latency_ms": item["latency_ms"],
                                "revision_round": active_round,
                                "fallback_used": resp.used_fallback,
                            },
                        )
                if task is not None:
                    task.final_state_json = _snapshot_state(
                        state, copies=copies, revision_round=active_round
                    )
                await session.commit()

        if failed_branches:
            for platform, exc in failed_branches:
                await _record_node_failure(
                    task_id,
                    seq_map[platform],
                    "copywrite",
                    exc,
                    branch_key=platform,
                    attempt=active_round + 1,
                    latency_ms=0,
                )
            raise failed_branches[0][1]

        return {
            "copies": copies,
            "revision_round": active_round,
            "audit_round": active_audit_round,
            "run_seq": run_seq,
        }

    async def audit(self, state: WorkflowState) -> dict[str, Any]:
        task_id = state["task_id"]
        run_seq = int(state.get("run_seq") or 0) + 1
        active_round = int(state.get("revision_round") or 0)
        t0 = time.perf_counter()
        await _emit_node_started(
            task_id, run_seq, "audit", revision_round=active_round
        )

        try:
            product = state.get("product") or {}
            copies = dict(state.get("copies") or {})
            rag_citations = list(state.get("rag_citations") or [])

            rule_res = run_rule_audit(copies, forbidden_terms=DEFAULT_FORBIDDEN_TERMS)

            system_prompt = (
                "你是广告合规与品牌调性审核专家。请结合规则引擎检查结果对多平台文案做二次语义审核，"
                "输出 JSON：{\"llm_score\": 0-100整数, \"passed\": bool, \"feedback\": \"修改或通过说明\", \"suggestions\": [\"...\"]}。"
            )
            user_prompt = (
                f"商品：{product.get('title')}\n"
                f"规则检查结果：{rule_res}\n"
                f"待审文案：{copies}\n"
            )
            resp = await self.llm_router.invoke_json(
                task_kind="audit",
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                tier="fast",
                context={
                    "product": product,
                    "copies": copies,
                    "rule_audit": rule_res,
                    "rag_citations": rag_citations,
                    "revision_round": active_round,
                },
            )
            llm_out = dict(resp.content_json or {})
            llm_passed = bool(llm_out.get("passed", True))
            raw_score = llm_out.get("llm_score", rule_res["rule_score"])
            if isinstance(raw_score, bool):
                llm_score = 85
            else:
                try:
                    llm_score = max(0, min(100, int(float(raw_score))))
                except (TypeError, ValueError, OverflowError):
                    llm_score = 85

            passed = bool(rule_res["passed"]) and llm_passed
            violations = list(rule_res["violations"])
            if not llm_passed and not violations:
                violations.append(
                    {
                        "platform": "all",
                        "type": "llm_audit",
                        "detail": str(llm_out.get("feedback") or "语义合规质检未通过"),
                        "severity": "medium",
                    }
                )
            audit_score = (
                min(int(rule_res["rule_score"]), llm_score)
                if not passed
                else int(round((int(rule_res["rule_score"]) + llm_score) / 2))
            )
            audit_feedback = str(llm_out.get("feedback") or "")
            if not passed and not audit_feedback:
                audit_feedback = "; ".join(v["detail"] for v in violations)

            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            output_payload = {
                "passed": passed,
                "audit_passed": passed,
                "score": audit_score,
                "audit_score": audit_score,
                "rule_score": rule_res["rule_score"],
                "llm_score": llm_score,
                "violations": violations,
                "feedback": audit_feedback,
                "revision_round": active_round,
                "fallback_used": resp.used_fallback,
            }

            async with db_session.async_session_maker() as session:
                task = await session.get(Task, task_id)
                if task is not None:
                    task.current_node = "audit"
                    task.revision_round = max(int(task.revision_round or 0), active_round)
                    task.total_prompt_tokens = (
                        task.total_prompt_tokens or 0
                    ) + resp.prompt_tokens
                    task.total_completion_tokens = (
                        task.total_completion_tokens or 0
                    ) + resp.completion_tokens
                    task.total_cost_cny = round(
                        (task.total_cost_cny or 0.0) + resp.cost_cny, 6
                    )
                    task.final_state_json = _snapshot_state(
                        state,
                        audit_passed=passed,
                        audit_score=audit_score,
                        audit_violations=violations,
                        audit_feedback=audit_feedback,
                        revision_round=active_round,
                    )
                    task.updated_at = utcnow()
                session.add(
                    TaskNodeRun(
                        task_id=task_id,
                        run_seq=run_seq,
                        node_name="audit",
                        attempt=active_round + 1,
                        status="COMPLETED",
                        cache_hit=False,
                        provider=resp.provider,
                        model=resp.model,
                        prompt_tokens=resp.prompt_tokens,
                        completion_tokens=resp.completion_tokens,
                        cost_cny=resp.cost_cny,
                        latency_ms=latency_ms,
                        output_json=output_payload,
                    )
                )
                await emit_task_event(
                    session,
                    task_id,
                    "node_completed",
                    {
                        "task_id": task_id,
                        "run_seq": run_seq,
                        "node_name": "audit",
                        "status": "COMPLETED",
                        "provider": resp.provider,
                        "model": resp.model,
                        "prompt_tokens": resp.prompt_tokens,
                        "completion_tokens": resp.completion_tokens,
                        "cost_cny": resp.cost_cny,
                        "latency_ms": latency_ms,
                        "audit_passed": passed,
                        "audit_score": audit_score,
                        "revision_round": active_round,
                        "fallback_used": resp.used_fallback,
                    },
                )
                await emit_task_event(
                    session,
                    task_id,
                    "audit_passed" if passed else "audit_failed",
                    {
                        "task_id": task_id,
                        "revision_round": active_round,
                        "audit_score": audit_score,
                        "violations": violations,
                        "feedback": audit_feedback,
                    },
                )

            return {
                "audit_passed": passed,
                "audit_score": audit_score,
                "audit_violations": violations,
                "audit_feedback": audit_feedback,
                "run_seq": run_seq,
            }
        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            await _record_node_failure(
                task_id,
                run_seq,
                "audit",
                exc,
                attempt=active_round + 1,
                latency_ms=latency_ms,
            )
            raise

    async def human_review(self, state: WorkflowState) -> dict[str, Any]:
        task_id = state["task_id"]
        interrupt_payload = {
            "task_id": task_id,
            "selling_points": list(state.get("selling_points") or []),
            "copies": dict(state.get("copies") or {}),
            "audit_score": int(state.get("audit_score") or 0),
            "audit_violations": list(state.get("audit_violations") or []),
            "rag_citations": list(state.get("rag_citations") or []),
        }

        # Guard against duplicate waiting_review emissions when LangGraph replays
        # this node on Command(resume=decision).
        async with db_session.async_session_maker() as session:
            task = await session.get(Task, task_id)
            if task is not None and task.current_node != "human_review":
                task.status = "WAITING_REVIEW"
                task.current_node = "human_review"
                task.final_state_json = _snapshot_state(state)
                task.updated_at = utcnow()
                await emit_task_event(
                    session,
                    task_id,
                    "waiting_review",
                    interrupt_payload,
                )

        decision = interrupt(interrupt_payload)
        if not isinstance(decision, dict):
            decision = {"action": "approve"}

        action = str(decision.get("action") or "approve")
        copies = dict(state.get("copies") or {})
        all_platforms = list(
            state.get("all_platforms")
            or list(copies.keys())
            or ["xiaohongshu", "taobao", "wechat"]
        )
        run_seq = int(state.get("run_seq") or 0) + 1

        updates: dict[str, Any] = {
            "review_action": action,
            "run_seq": run_seq,
        }

        if action in {"approve", "edit_copy"}:
            edited_copies = decision.get("edited_copies")
            if isinstance(edited_copies, dict):
                for plat, content in edited_copies.items():
                    if isinstance(content, dict):
                        copies[plat] = {**copies.get(plat, {}), **content}
            updates["copies"] = copies
            updates["review_feedback"] = str(decision.get("feedback") or "")

        elif action == "rerun_platform":
            selected = (
                decision.get("platforms")
                or decision.get("target_platforms")
                or all_platforms
            )
            target_platforms = [p for p in selected if p in all_platforms] or list(
                selected
            )
            async with db_session.async_session_maker() as session:
                stmt = select(TaskNodeRun).where(
                    TaskNodeRun.task_id == task_id,
                    TaskNodeRun.status != "STALE",
                    or_(
                        and_(
                            TaskNodeRun.node_name == "copywrite",
                            TaskNodeRun.branch_key.in_(target_platforms),
                        ),
                        TaskNodeRun.node_name == "audit",
                    ),
                )
                stale_rows = (await session.execute(stmt)).scalars().all()
                for row in stale_rows:
                    row.status = "STALE"
                await session.commit()

            updates["target_platforms"] = target_platforms
            updates["all_platforms"] = all_platforms
            updates["review_feedback"] = str(
                decision.get("feedback") or "请优化所选平台文案表达"
            )
            updates["audit_round"] = 0
            updates["audit_passed"] = True
            updates["audit_feedback"] = ""
            updates["audit_violations"] = []

        elif action == "rerun_from_analyze":
            edited_analysis = decision.get("edited_analysis")
            has_edited_analysis = isinstance(edited_analysis, dict) and bool(edited_analysis)
            stale_node_names = (
                ["copywrite", "audit"]
                if has_edited_analysis
                else ["analyze", "copywrite", "audit"]
            )
            async with db_session.async_session_maker() as session:
                stmt = select(TaskNodeRun).where(
                    TaskNodeRun.task_id == task_id,
                    TaskNodeRun.node_name.in_(stale_node_names),
                    TaskNodeRun.status != "STALE",
                )
                stale_rows = (await session.execute(stmt)).scalars().all()
                stale_ids: list[int] = []
                for row in stale_rows:
                    row.status = "STALE"
                    stale_ids.append(row.id)
                await emit_task_event(
                    session,
                    task_id,
                    "node_stale",
                    {
                        "task_id": task_id,
                        "stale_nodes": stale_node_names,
                        "stale_run_ids": stale_ids,
                    },
                )

            updates["all_platforms"] = all_platforms
            updates["target_platforms"] = all_platforms
            updates["audit_round"] = 0
            updates["audit_passed"] = True
            updates["audit_feedback"] = ""
            updates["audit_violations"] = []

            if has_edited_analysis:
                if "selling_points" in edited_analysis and isinstance(
                    edited_analysis["selling_points"], list
                ):
                    updates["selling_points"] = [
                        str(s) for s in edited_analysis["selling_points"] if str(s).strip()
                    ]
                if edited_analysis.get("target_audience"):
                    updates["target_audience"] = str(edited_analysis["target_audience"])
                if edited_analysis.get("tone_guidance"):
                    updates["tone_guidance"] = str(edited_analysis["tone_guidance"])
                if "compliance_notes" in edited_analysis and isinstance(
                    edited_analysis["compliance_notes"], list
                ):
                    updates["compliance_notes"] = [
                        str(n) for n in edited_analysis["compliance_notes"]
                    ]
                updates["review_action"] = "rerun_from_analyze_edited"
                updates["review_feedback"] = str(
                    decision.get("feedback") or "人工编辑卖点并重跑下游"
                )
            else:
                updates["review_action"] = "rerun_from_analyze"
                updates["review_feedback"] = str(
                    decision.get("feedback") or "请重新分析核心卖点并生成文案"
                )
        else:
            updates["review_action"] = "approve"

        async with db_session.async_session_maker() as session:
            task = await session.get(Task, task_id)
            if task is not None:
                task.status = "RUNNING"
                task.current_node = "human_review"
                task.revision_round = max(
                    int(task.revision_round or 0),
                    int(updates.get("revision_round", state.get("revision_round", 0))),
                )
                task.final_state_json = _snapshot_state(state, **updates)
                task.updated_at = utcnow()
            session.add(
                TaskNodeRun(
                    task_id=task_id,
                    run_seq=run_seq,
                    node_name="human_review",
                    status="COMPLETED",
                    output_json={
                        "action": action,
                        "target_platforms": updates.get("target_platforms"),
                        "feedback": updates.get("review_feedback"),
                    },
                )
            )
            await emit_task_event(
                session,
                task_id,
                "review_resumed",
                {
                    "task_id": task_id,
                    "action": action,
                    "target_platforms": updates.get("target_platforms"),
                    "feedback": updates.get("review_feedback"),
                },
            )

        return updates

    async def export(self, state: WorkflowState) -> dict[str, Any]:
        task_id = state["task_id"]
        run_seq = int(state.get("run_seq") or 0) + 1
        rev_round = int(state.get("revision_round") or 0)
        t0 = time.perf_counter()
        await _emit_node_started(task_id, run_seq, "export", revision_round=rev_round)

        try:
            async with db_session.async_session_maker() as session:
                task = await session.get(Task, task_id)
                if task is None:
                    raise ValueError(f"Task {task_id} not found during export")

                metrics = {
                    "total_prompt_tokens": int(task.total_prompt_tokens or 0),
                    "total_completion_tokens": int(task.total_completion_tokens or 0),
                    "total_tokens": int(task.total_prompt_tokens or 0)
                    + int(task.total_completion_tokens or 0),
                    "total_cost_cny": float(task.total_cost_cny or 0.0),
                    "saved_tokens": int(task.saved_tokens or 0),
                }
                export_paths = export_task_artifacts(
                    task_id=task_id,
                    task_title=task.title,
                    state=_snapshot_state(state),
                    metrics=metrics,
                    export_dir=settings.export_dir,
                )
                for fmt, path in export_paths.items():
                    session.add(
                        TaskExport(
                            task_id=task_id,
                            format=fmt,
                            file_path=path,
                        )
                    )
                latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
                task.status = "COMPLETED"
                task.current_node = "export"
                task.revision_round = max(int(task.revision_round or 0), rev_round)
                task.final_state_json = _snapshot_state(state, export_paths=export_paths)
                task.updated_at = utcnow()
                session.add(
                    TaskNodeRun(
                        task_id=task_id,
                        run_seq=run_seq,
                        node_name="export",
                        status="COMPLETED",
                        latency_ms=latency_ms,
                        output_json={"export_paths": export_paths},
                    )
                )
                await emit_task_event(
                    session,
                    task_id,
                    "node_completed",
                    {
                        "task_id": task_id,
                        "run_seq": run_seq,
                        "node_name": "export",
                        "status": "COMPLETED",
                        "latency_ms": latency_ms,
                        "export_paths": export_paths,
                    },
                )
                await emit_task_event(
                    session,
                    task_id,
                    "task_completed",
                    {
                        "task_id": task_id,
                        "export_paths": export_paths,
                        "audit_score": int(state.get("audit_score") or 0),
                    },
                )
            return {"export_paths": export_paths, "run_seq": run_seq}
        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
            await _record_node_failure(
                task_id, run_seq, "export", exc, latency_ms=latency_ms
            )
            raise
