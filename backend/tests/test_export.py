"""Tests for 4-sheet Excel (.xlsx) and Markdown (.md) export generation."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from app.services.export_service import export_task_artifacts


def test_export_generates_4sheet_xlsx_and_complete_markdown(tmp_path: Path) -> None:
    state = {
        "product": {
            "title": "透润修护玻尿酸精华液 30ml",
            "category": "美妆护肤",
            "price": "¥198",
        },
        "selling_points": [
            "五重大小分子玻尿酸复配，表层锁水+肌底补水",
            "添加2%泛醇B5与积雪草提取物，舒缓换季泛红",
        ],
        "target_audience": "换季干燥肌与通勤护肤人群",
        "tone_guidance": "专业克制、温和真实",
        "compliance_notes": ["严禁使用绝对化极限词与医疗宣称"],
        "copies": {
            "xiaohongshu": {
                "title": "真实使用一周｜玻尿酸精华值不值得入手？",
                "body": "清润好吸收，换季早晚打底不粘腻，温和补水维稳体验扎实。" * 3,
                "tags": ["#美妆护肤", "#真实测评"],
                "citations_used": ["品效工坊品牌内容调性与真实性准则"],
            },
            "taobao": {
                "title": "透润修护玻尿酸精华液 30ml ¥198",
                "selling_points": ["五重玻尿酸复配", "2%泛醇B5舒缓"],
                "body": "透明成分参数与日常护肤体验拆解。",
                "tags": ["美妆护肤", "官方规格"],
                "citations_used": ["全渠道视觉节奏与卖点分层表达规范"],
            },
            "wechat": {
                "title": "理性种草｜拆解补水精华的真实细节",
                "body": "一、痛点分析\n二、成分拆解\n三、使用建议",
                "tags": ["美妆护肤", "深度测评"],
                "citations_used": ["护肤个护与食品母婴类目温和沟通指引"],
            },
        },
        "rag_citations": [
            {
                "doc_title": "品效工坊品牌内容调性与真实性准则",
                "category": "brand_guideline",
                "score": 0.87,
                "content": "品牌内容需保持专业、克制、有温度、可验证的沟通口吻。",
            }
        ],
        "audit_passed": True,
        "audit_score": 97,
        "audit_violations": [],
        "revision_round": 1,
    }
    metrics = {
        "total_prompt_tokens": 1200,
        "total_completion_tokens": 800,
        "total_tokens": 2000,
        "saved_tokens": 350,
        "total_cost_cny": 0.0088,
    }

    paths = export_task_artifacts(
        task_id="task-export-001",
        task_title="透润修护玻尿酸精华液 30ml",
        state=state,
        metrics=metrics,
        export_dir=str(tmp_path),
    )

    xlsx_path = Path(paths["xlsx"])
    md_path = Path(paths["md"])
    assert xlsx_path.is_file()
    assert md_path.is_file()

    wb = load_workbook(xlsx_path)
    assert wb.sheetnames == ["概览与指标", "卖点分析", "多平台文案", "RAG引用与审核"]
    for name in wb.sheetnames:
        ws = wb[name]
        assert ws.max_row >= 2
        non_empty_cells = [
            cell.value
            for row in ws.iter_rows(values_only=False)
            for cell in row
            if cell.value not in (None, "")
        ]
        assert len(non_empty_cells) >= 4

    md_text = md_path.read_text(encoding="utf-8")
    assert "透润修护玻尿酸精华液 30ml" in md_text
    assert "五重大小分子玻尿酸复配" in md_text
    assert "品效工坊品牌内容调性与真实性准则" in md_text
    assert "xiaohongshu" in md_text
    assert "taobao" in md_text
    assert "wechat" in md_text
