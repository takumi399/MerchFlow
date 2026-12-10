"""Deterministic Advertising Law and platform format compliance rule engine."""

from __future__ import annotations

from typing import Any

DEFAULT_FORBIDDEN_TERMS: list[str] = [
    "第一",
    "顶级",
    "国家级",
    "100%有效",
    "全网最低",
    "根治",
    "特效",
    "绝对",
    "唯一",
    "史上最",
    "最有效",
]

# Natural everyday collocations that are NOT Advertising Law violations.
_SAFE_COLLOCATIONS: dict[str, list[str]] = {
    "第一": [
        "第一次",
        "第一周",
        "第一天",
        "第一眼",
        "第一时间",
        "第一印象",
        "第一批",
        "第一步",
        "第一层",
        "第一代",
        "第一口",
        "第一晚",
        "第一瓶",
        "第一支",
        "第一感",
    ],
    "唯一": [
        "唯一缺点",
        "唯一不足",
        "唯一遗憾",
        "唯一槽点",
        "唯一小缺点",
        "唯一需要注意",
    ],
    "绝对": [
        "绝对不是",
        "绝对并非",
        "绝对值",
        "绝对湿度",
        "绝对温度",
    ],
    "特效": [
        "滤镜特效",
        "美颜特效",
        "无特效",
        "不加特效",
        "视觉特效",
    ],
}


def _contains_forbidden_term(text: str, term: str) -> bool:
    """Check for a forbidden term after masking benign everyday collocations."""
    if not term or term not in text:
        return False
    cleaned = text
    for safe in _SAFE_COLLOCATIONS.get(term, []):
        cleaned = cleaned.replace(safe, "")
    return term in cleaned


def run_rule_audit(
    copies: dict[str, dict[str, Any]],
    forbidden_terms: list[str] | None = None,
) -> dict[str, Any]:
    """Audit generated platform copies against Advertising Law and platform structural rules.

    Returns:
        {"passed": bool, "violations": list[dict], "rule_score": int}
    """
    terms = list(dict.fromkeys(forbidden_terms or DEFAULT_FORBIDDEN_TERMS))
    violations: list[dict[str, Any]] = []
    penalty = 0

    if not copies:
        return {
            "passed": False,
            "violations": [
                {
                    "platform": "all",
                    "type": "missing_copies",
                    "detail": "未生成任何平台文案",
                    "severity": "high",
                }
            ],
            "rule_score": 0,
        }

    for platform, copy in copies.items():
        if not isinstance(copy, dict):
            violations.append(
                {
                    "platform": platform,
                    "type": "invalid_structure",
                    "detail": "文案结构必须为对象",
                    "severity": "high",
                }
            )
            penalty += 25
            continue

        title = str(copy.get("title") or "").strip()
        body = str(copy.get("body") or "").strip()
        tags = copy.get("tags") or []
        citations = copy.get("citations_used") or []
        selling_points = copy.get("selling_points")

        combined_text = "\n".join(
            [
                title,
                body,
                " ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags),
                " ".join(str(s) for s in selling_points)
                if isinstance(selling_points, list)
                else "",
            ]
        )

        # 1. Advertising Law forbidden terms
        for term in terms:
            if _contains_forbidden_term(combined_text, term):
                violations.append(
                    {
                        "platform": platform,
                        "type": "forbidden_word",
                        "term": term,
                        "detail": f"命中广告法/平台禁用词「{term}」",
                        "severity": "high",
                    }
                )
                penalty += 25

        # 2. Platform structure & length rules
        if not title:
            violations.append(
                {
                    "platform": platform,
                    "type": "missing_title",
                    "detail": f"{platform} 文案缺少标题",
                    "severity": "medium",
                }
            )
            penalty += 15

        if platform == "xiaohongshu":
            body_len = len(body)
            if body_len < 80 or body_len > 600:
                violations.append(
                    {
                        "platform": platform,
                        "type": "length_rule",
                        "detail": f"小红书正文长度需在 80-600 字之间（当前 {body_len} 字）",
                        "severity": "medium",
                    }
                )
                penalty += 15
            if not isinstance(tags, list) or len(tags) < 2:
                violations.append(
                    {
                        "platform": platform,
                        "type": "missing_tags",
                        "detail": "小红书文案需至少包含 2 个话题标签",
                        "severity": "medium",
                    }
                )
                penalty += 15

        elif platform == "taobao":
            if not isinstance(selling_points, list) or len(selling_points) == 0:
                violations.append(
                    {
                        "platform": platform,
                        "type": "missing_selling_points",
                        "detail": "淘宝详情文案需包含结构化卖点列表 (selling_points)",
                        "severity": "medium",
                    }
                )
                penalty += 15
            if not body:
                violations.append(
                    {
                        "platform": platform,
                        "type": "missing_body",
                        "detail": "淘宝详情文案正文不能为空",
                        "severity": "medium",
                    }
                )
                penalty += 15

        elif platform == "wechat":
            if not body:
                violations.append(
                    {
                        "platform": platform,
                        "type": "missing_body",
                        "detail": "公众号图文正文不能为空",
                        "severity": "medium",
                    }
                )
                penalty += 15

        # 3. Grounding citations requirement
        if not isinstance(citations, list) or len(citations) == 0:
            violations.append(
                {
                    "platform": platform,
                    "type": "missing_citations",
                    "detail": f"{platform} 文案缺少知识库引用溯源 (citations_used)",
                    "severity": "medium",
                }
            )
            penalty += 15

    rule_score = max(0, 100 - penalty)
    return {
        "passed": len(violations) == 0,
        "violations": violations,
        "rule_score": rule_score,
    }
