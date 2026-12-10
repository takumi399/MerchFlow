"""Product ingestion service supporting sample, raw text, and SSRF-safe URL scraping."""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup

from app.data.samples import get_sample_by_id
from app.services.ssrf_guard import safe_fetch_html

_PRICE_RE = re.compile(r"(?:¥|￥|RMB\s*|CNY\s*)\s*\d+(?:[.,]\d{1,2})?")


def _extract_highlights(text: str, limit: int = 5) -> list[str]:
    """Extract candidate bullet highlights from raw product text."""
    lines = [
        line.strip(" -•*·\t")
        for line in re.split(r"[\n\r]+|[。；;]", text)
        if len(line.strip()) >= 8
    ]
    deduped: list[str] = []
    for line in lines:
        if line not in deduped:
            deduped.append(line[:120])
        if len(deduped) >= limit:
            break
    return deduped or ["高性价比日常好物"]


def _infer_category(text: str) -> str:
    """Heuristically infer product category from text keywords."""
    rules = [
        ("美妆护肤", ["精华", "玻尿酸", "护肤", "面霜", "防晒", "口红", "敏感肌"]),
        ("数码影音", ["耳机", "降噪", "蓝牙", "音箱", "键盘", "鼠标", "显示器"]),
        ("家居办公", ["工学椅", "办公", "桌椅", "收纳", "床垫", "台灯"]),
        ("食品饮品", ["抹茶", "咖啡", "零食", "茶", "牛奶", "低卡", "拿铁"]),
        ("宠物用品", ["猫", "狗", "冻干", "宠物", "猫粮", "狗粮"]),
        ("母婴儿童", ["儿童", "宝宝", "母婴", "吸管杯", "幼儿园"]),
        ("户外运动", ["露营", "户外", "纯钛", "徒步", "登山"]),
        ("个护电器", ["直发", "吹风机", "卷发", "剃须", "美容仪"]),
    ]
    for category, keywords in rules:
        if any(kw in text for kw in keywords):
            return category
    return "精选好物"


def _parse_text_to_product(
    raw_text: str,
    *,
    title_hint: str | None = None,
    source_url: str | None = None,
    sample_id: str | None = None,
) -> dict[str, Any]:
    cleaned = raw_text.strip()
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    title = (title_hint or "").strip()
    if not title and lines:
        first_line = re.sub(r"^(品名|商品名称|标题)[：:]\s*", "", lines[0])
        title = first_line[:80]
    if not title:
        title = "未命名商品"

    price_match = _PRICE_RE.search(cleaned)
    price = price_match.group(0).replace(" ", "") if price_match else "价格待定"
    category = _infer_category(cleaned)
    highlights = _extract_highlights(cleaned)
    return {
        "title": title,
        "price": price,
        "category": category,
        "highlights": highlights,
        "raw_text": cleaned,
        "source_url": source_url,
        "sample_id": sample_id,
    }


def _parse_html_to_product(html: str, final_url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(" ", strip=True)

    meta_desc = ""
    meta_tag = soup.find("meta", attrs={"name": re.compile(r"description", re.I)})
    if meta_tag and meta_tag.get("content"):
        meta_desc = str(meta_tag["content"]).strip()

    body_text = soup.get_text("\n", strip=True)
    combined = "\n".join(part for part in [title, meta_desc, body_text[:4000]] if part)
    return _parse_text_to_product(
        combined,
        title_hint=title[:80] if title else None,
        source_url=final_url,
        sample_id=None,
    )


async def ingest_product(
    source_type: str,
    source_url: str | None,
    raw_text: str | None,
    sample_id: str | None,
) -> dict[str, Any]:
    """Ingest product metadata from sample, pasted text, or SSRF-protected URL."""
    if source_type == "sample":
        if not sample_id:
            raise ValueError("sample_id is required for source_type='sample'")
        sample = get_sample_by_id(sample_id)
        if not sample:
            raise ValueError(f"Unknown sample_id: {sample_id}")
        return {
            "title": sample["title"],
            "price": sample["price"],
            "category": sample["category"],
            "highlights": list(sample["highlights"]),
            "raw_text": sample["raw_text"],
            "source_url": None,
            "sample_id": sample["id"],
        }

    if source_type == "text":
        if not raw_text or not raw_text.strip():
            raise ValueError("raw_text is required for source_type='text'")
        return _parse_text_to_product(raw_text)

    if source_type == "url":
        if not source_url or not source_url.strip():
            raise ValueError("source_url is required for source_type='url'")
        final_url, html = await safe_fetch_html(source_url.strip())
        return _parse_html_to_product(html, final_url)

    raise ValueError(f"Unsupported source_type: {source_type}")
