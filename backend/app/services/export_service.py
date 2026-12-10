"""Export service generating 4-sheet Excel (.xlsx) and Markdown (.md) deliverables."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


_ILLEGAL_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_excel_cell(value: Any) -> Any:
    """Strip illegal XML control chars and neutralize Excel formula injection."""
    if not isinstance(value, str):
        return value
    cleaned = _ILLEGAL_XML_CHARS_RE.sub("", value)
    if cleaned.startswith(_FORMULA_PREFIXES) or cleaned.lstrip(" \t\r\n").startswith(
        ("=", "+", "-", "@")
    ):
        return f"'{cleaned}"
    return cleaned


def _append_safe_row(ws: Any, row: list[Any]) -> None:
    ws.append([_safe_excel_cell(cell) for cell in row])


def _style_header(row: Any) -> None:
    fill = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")
    font = Font(bold=True, color="1E1B4B")
    for cell in row:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def export_task_artifacts(
    task_id: str,
    task_title: str,
    state: dict[str, Any],
    metrics: dict[str, Any],
    export_dir: str,
) -> dict[str, str]:
    """Generate `.xlsx` (4 sheets) and `.md` report for a completed task."""
    out_dir = Path(export_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    product = state.get("product") or {}
    selling_points = list(state.get("selling_points") or [])
    target_audience = str(state.get("target_audience") or "")
    tone_guidance = str(state.get("tone_guidance") or "")
    compliance_notes = list(state.get("compliance_notes") or [])
    copies = dict(state.get("copies") or {})
    rag_citations = list(state.get("rag_citations") or [])
    audit_passed = bool(state.get("audit_passed", True))
    audit_score = int(state.get("audit_score", 0))
    audit_violations = list(state.get("audit_violations") or [])
    revision_round = int(state.get("revision_round", 0))

    # --- 1. Build 4-sheet XLSX ---
    wb = Workbook()

    # Sheet 1: 概览与指标
    ws1 = wb.active
    ws1.title = "概览与指标"
    ws1.append(["指标项", "内容/数值"])
    _style_header(ws1[1])
    overview_rows = [
        ("任务 ID", task_id),
        ("任务标题", task_title),
        ("商品名称", str(product.get("title") or task_title)),
        ("商品类目", str(product.get("category") or "-")),
        ("商品价格", str(product.get("price") or "-")),
        ("目标平台", ", ".join(copies.keys()) or "-"),
        ("审核通过", "通过" if audit_passed else "未通过"),
        ("合规评分", audit_score),
        ("修订轮次", revision_round),
        ("Prompt Tokens", int(metrics.get("total_prompt_tokens", 0))),
        ("Completion Tokens", int(metrics.get("total_completion_tokens", 0))),
        ("总消耗 Tokens", int(metrics.get("total_tokens", 0))),
        ("缓存节省 Tokens", int(metrics.get("saved_tokens", 0))),
        ("预估总成本 (CNY)", float(metrics.get("total_cost_cny", 0.0))),
    ]
    for k, v in overview_rows:
        _append_safe_row(ws1, [k, v])
    ws1.column_dimensions["A"].width = 24
    ws1.column_dimensions["B"].width = 64

    # Sheet 2: 卖点分析
    ws2 = wb.create_sheet(title="卖点分析")
    ws2.append(["分析维度", "内容详情"])
    _style_header(ws2[1])
    for idx, sp in enumerate(selling_points or ["暂无提炼卖点"], start=1):
        _append_safe_row(ws2, [f"核心卖点 {idx}", str(sp)])
    _append_safe_row(ws2, ["目标受众", target_audience or "-"])
    _append_safe_row(ws2, ["调性建议", tone_guidance or "-"])
    for idx, note in enumerate(compliance_notes or ["无额外风险备注"], start=1):
        _append_safe_row(ws2, [f"合规提示 {idx}", str(note)])
    ws2.column_dimensions["A"].width = 22
    ws2.column_dimensions["B"].width = 78

    # Sheet 3: 多平台文案
    ws3 = wb.create_sheet(title="多平台文案")
    ws3.append(["平台", "标题", "正文", "卖点/标签", "知识库引用"])
    _style_header(ws3[1])
    for platform, copy in copies.items():
        if not isinstance(copy, dict):
            continue
        tags = copy.get("tags") or []
        sps = copy.get("selling_points") or []
        meta_parts = []
        if sps:
            meta_parts.append("卖点: " + " | ".join(str(x) for x in sps))
        if tags:
            meta_parts.append("标签: " + " ".join(str(x) for x in tags))
        citations_used = copy.get("citations_used") or []
        _append_safe_row(
            ws3,
            [
                platform,
                str(copy.get("title") or ""),
                str(copy.get("body") or ""),
                "\n".join(meta_parts) or "-",
                ", ".join(str(c) for c in citations_used) or "-",
            ],
        )
    ws3.column_dimensions["A"].width = 16
    ws3.column_dimensions["B"].width = 36
    ws3.column_dimensions["C"].width = 64
    ws3.column_dimensions["D"].width = 34
    ws3.column_dimensions["E"].width = 32

    # Sheet 4: RAG引用与审核
    ws4 = wb.create_sheet(title="RAG引用与审核")
    ws4.append(["类型", "文档/平台", "分类/严重度", "相关度/状态", "摘要内容"])
    _style_header(ws4[1])
    if rag_citations:
        for cit in rag_citations:
            if not isinstance(cit, dict):
                continue
            _append_safe_row(
                ws4,
                [
                    "RAG引用",
                    str(cit.get("doc_title") or "-"),
                    str(cit.get("category") or "-"),
                    str(cit.get("score") or "-"),
                    str(cit.get("content") or "")[:300],
                ],
            )
    else:
        _append_safe_row(ws4, ["RAG引用", "-", "-", "-", "无外部知识库引用记录"])

    if audit_violations:
        for vio in audit_violations:
            if not isinstance(vio, dict):
                continue
            _append_safe_row(
                ws4,
                [
                    "审核问题",
                    str(vio.get("platform") or "-"),
                    str(vio.get("severity") or "-"),
                    str(vio.get("type") or "-"),
                    str(vio.get("detail") or ""),
                ],
            )
    else:
        _append_safe_row(
            ws4, ["审核结论", "全部平台", "pass", str(audit_score), "未检出广告法违规或结构缺失"]
        )
    ws4.column_dimensions["A"].width = 14
    ws4.column_dimensions["B"].width = 32
    ws4.column_dimensions["C"].width = 20
    ws4.column_dimensions["D"].width = 16
    ws4.column_dimensions["E"].width = 68

    xlsx_path = str(out_dir / f"{task_id}.xlsx")
    wb.save(xlsx_path)

    # --- 2. Build Markdown Report ---
    md_lines: list[str] = [
        f"# MerchFlow 品效工坊 — 内容生成与合规交付报告",
        "",
        f"- **任务标题**: {task_title}",
        f"- **任务 ID**: `{task_id}`",
        f"- **商品名称**: {product.get('title') or task_title}",
        f"- **类目 / 价格**: {product.get('category') or '-'} / {product.get('price') or '-'}",
        f"- **合规审核**: {'通过' if audit_passed else '未通过'}（评分 {audit_score}，修订轮次 {revision_round}）",
        f"- **Token 与成本**: Prompt {metrics.get('total_prompt_tokens', 0)} + Completion {metrics.get('total_completion_tokens', 0)} "
        f"| 缓存节省 {metrics.get('saved_tokens', 0)} Tokens | ¥{float(metrics.get('total_cost_cny', 0.0)):.6f}",
        "",
        "## 一、核心卖点与策略分析",
        "",
        f"- **目标受众**: {target_audience or '-'}",
        f"- **调性建议**: {tone_guidance or '-'}",
        "",
        "### 核心卖点",
    ]
    for sp in selling_points:
        md_lines.append(f"- {sp}")
    if compliance_notes:
        md_lines.extend(["", "### 合规提示"])
        for note in compliance_notes:
            md_lines.append(f"- {note}")

    md_lines.extend(["", "## 二、多平台交付文案", ""])
    platform_labels = {
        "xiaohongshu": "小红书种草笔记",
        "taobao": "淘宝/天猫商品详情",
        "wechat": "微信公众号图文",
    }
    for platform, copy in copies.items():
        if not isinstance(copy, dict):
            continue
        label = platform_labels.get(platform, platform)
        md_lines.append(f"### {label} (`{platform}`)")
        md_lines.append("")
        md_lines.append(f"**标题**: {copy.get('title') or '-'}")
        md_lines.append("")
        if copy.get("selling_points"):
            md_lines.append("**结构化卖点**:")
            for sp in copy["selling_points"]:
                md_lines.append(f"- {sp}")
            md_lines.append("")
        md_lines.append("**正文**:")
        md_lines.append("")
        md_lines.append(str(copy.get("body") or ""))
        md_lines.append("")
        if copy.get("tags"):
            md_lines.append(
                "**标签**: " + " ".join(str(t) for t in copy.get("tags", []))
            )
        if copy.get("citations_used"):
            md_lines.append(
                "**知识库引用**: "
                + ", ".join(str(c) for c in copy.get("citations_used", []))
            )
        md_lines.append("")

    md_lines.extend(["## 三、RAG 知识库引用溯源", ""])
    if rag_citations:
        for cit in rag_citations:
            if not isinstance(cit, dict):
                continue
            md_lines.append(
                f"- **[{cit.get('category', '-')}] {cit.get('doc_title', '-')}** "
                f"(score={cit.get('score', 0)}): {str(cit.get('content', ''))[:160]}"
            )
    else:
        md_lines.append("- 无引用记录")

    md_path = str(out_dir / f"{task_id}.md")
    Path(md_path).write_text("\n".join(md_lines), encoding="utf-8")

    return {"xlsx": xlsx_path, "md": md_path}
