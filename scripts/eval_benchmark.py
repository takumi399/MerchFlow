#!/usr/bin/env python3
"""10-Product End-to-End Benchmark for MerchFlow Agentic Workflow.

Compares:
  Scenario A (Baseline): Full rerun on human review tweak with node cache OFF.
  Scenario B (Optimized): Partial single-platform rerun (rerun_platform) with node cache ON.

Usage:
  cd backend && uv run python ../scripts/eval_benchmark.py
  cd backend && uv run python ../scripts/eval_benchmark.py --db /tmp/merchflow_eval.db
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

# Ensure `backend/` is on sys.path when invoked from anywhere
REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run 10-product MerchFlow workflow benchmark.")
    parser.add_argument(
        "--db",
        default="/tmp/merchflow_eval.db",
        help="Path to isolated SQLite database for benchmark (default: /tmp/merchflow_eval.db).",
    )
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "docs" / "benchmark_results.json"),
        help="Path to write JSON benchmark report.",
    )
    parser.add_argument(
        "--real-llm",
        action="store_true",
        help="Use configured real LLM API keys instead of deterministic mock mode.",
    )
    return parser.parse_args()


async def run_benchmark(db_path: Path, out_path: Path, use_real_llm: bool) -> dict[str, Any]:
    # Clean previous isolated benchmark DB files so every run is deterministic
    ckpt_path = db_path.with_suffix(".checkpoints.db")
    export_dir = db_path.parent / "merchflow_eval_exports"
    for p in (db_path, ckpt_path):
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(f"{p}{suffix}")
            if candidate.exists():
                candidate.unlink()
    export_dir.mkdir(parents=True, exist_ok=True)

    # Configure environment BEFORE importing app modules
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"
    os.environ["CHECKPOINTER_DB_PATH"] = str(ckpt_path)
    os.environ["EXPORT_DIR"] = str(export_dir)
    if not use_real_llm:
        os.environ["FORCE_MOCK_LLM"] = "true"

    from langgraph.types import Command
    from sqlalchemy import delete, select

    from app.config import settings
    from app.data.samples import BUILTIN_SAMPLES
    from app.db.init_db import init_db
    from app.db.session import configure_db
    import app.db.session as db_session
    from app.graph.checkpointer import get_checkpointer
    from app.graph.workflow import build_workflow
    from app.models.entities import NodeCache, Task, TaskNodeRun

    # Sync settings and reconfigure engine/sessionmaker BEFORE init_db
    settings.database_url = f"sqlite+aiosqlite:///{db_path}"
    settings.checkpointer_db_path = str(ckpt_path)
    settings.export_dir = str(export_dir)
    if not use_real_llm:
        settings.force_mock_llm = True

    configure_db(settings.database_url)
    await init_db()

    platforms = ["xiaohongshu", "taobao", "wechat"]
    review_feedback = "请突出核心痛点对比与真实使用场景，小红书开头更有网感，避免空洞形容词。"

    async def execute_task_lifecycle(
        compiled_graph: Any,
        *,
        sample: dict[str, Any],
        use_cache: bool,
        scenario: str,
    ) -> dict[str, Any]:
        """Run initial workflow -> interrupt -> feedback tweak -> approve -> export."""
        t0 = time.perf_counter()
        task_ids: list[str] = []

        async def create_task_record(title_suffix: str) -> tuple[str, str]:
            task_id = str(uuid.uuid4())
            thread_id = f"bench-{scenario}-{sample['id']}-{uuid.uuid4().hex[:8]}"
            async with db_session.async_session_maker() as session:
                task = Task(
                    id=task_id,
                    thread_id=thread_id,
                    title=f"{sample['title']} ({title_suffix})",
                    source_type="sample",
                    source_input=sample["id"],
                    sample_id=sample["id"],
                    platforms_json=list(platforms),
                    use_cache=use_cache,
                    status="RUNNING",
                )
                session.add(task)
                await session.commit()
            task_ids.append(task_id)
            return task_id, thread_id

        # Step 1: Initial full run across 3 platforms (pauses at human_review interrupt)
        task_id_1, thread_id_1 = await create_task_record(f"{scenario}-init")
        config_1 = {"configurable": {"thread_id": thread_id_1}}
        initial_state = {
            "task_id": task_id_1,
            "thread_id": thread_id_1,
            "source_type": "sample",
            "source_url": None,
            "raw_text": None,
            "sample_id": sample["id"],
            "use_cache": use_cache,
            "target_platforms": list(platforms),
            "all_platforms": list(platforms),
            "revision_round": 0,
            "run_seq": 0,
        }
        await compiled_graph.ainvoke(initial_state, config=config_1)

        if scenario == "baseline":
            # Scenario A: Simulate full rerun from scratch with cache OFF + feedback, then approve
            await compiled_graph.ainvoke(Command(resume={"action": "approve"}), config=config_1)

            task_id_2, thread_id_2 = await create_task_record("baseline-full-rerun")
            config_2 = {"configurable": {"thread_id": thread_id_2}}
            rerun_state = {
                "task_id": task_id_2,
                "thread_id": thread_id_2,
                "source_type": "sample",
                "source_url": None,
                "raw_text": None,
                "sample_id": sample["id"],
                "use_cache": False,
                "target_platforms": list(platforms),
                "all_platforms": list(platforms),
                "review_feedback": review_feedback,
                "revision_round": 0,
                "run_seq": 0,
            }
            await compiled_graph.ainvoke(rerun_state, config=config_2)
            await compiled_graph.ainvoke(Command(resume={"action": "approve"}), config=config_2)
        else:
            # Scenario B: Partial single-platform rerun on same thread, then approve
            await compiled_graph.ainvoke(
                Command(
                    resume={
                        "action": "rerun_platform",
                        "target_platforms": ["xiaohongshu"],
                        "feedback": review_feedback,
                    }
                ),
                config=config_1,
            )
            await compiled_graph.ainvoke(Command(resume={"action": "approve"}), config=config_1)

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)

        # Aggregate exact DB metrics across task(s) created in this scenario
        async with db_session.async_session_maker() as session:
            tasks_res = await session.execute(select(Task).where(Task.id.in_(task_ids)))
            tasks = tasks_res.scalars().all()

            runs_res = await session.execute(
                select(TaskNodeRun).where(TaskNodeRun.task_id.in_(task_ids))
            )
            runs = runs_res.scalars().all()

        prompt_tokens = sum(t.total_prompt_tokens for t in tasks)
        completion_tokens = sum(t.total_completion_tokens for t in tasks)
        total_tokens = prompt_tokens + completion_tokens
        total_cost_cny = round(sum(t.total_cost_cny for t in tasks), 6)
        saved_tokens = sum(t.saved_tokens for t in tasks)

        audit_runs = [r for r in runs if r.node_name == "audit"]
        audit_loops_triggered = sum(
            1 for r in audit_runs if r.status in ("FAILED", "RETRY") or (r.output_json or {}).get("audit_passed") is False
        )
        audit_passed_count = sum(
            1 for r in audit_runs if (r.output_json or {}).get("audit_passed") is True
        )
        cache_hits = sum(1 for r in runs if r.cache_hit)

        return {
            "sample_id": sample["id"],
            "title": sample["title"],
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "total_cost_cny": total_cost_cny,
            "saved_tokens": saved_tokens,
            "cache_hits": cache_hits,
            "latency_ms": latency_ms,
            "audit_runs": len(audit_runs),
            "audit_loops_triggered": audit_loops_triggered,
            "audit_passed": audit_passed_count > 0,
            "node_runs_count": len(runs),
        }

    per_product: list[dict[str, Any]] = []
    async with get_checkpointer() as checkpointer:
        compiled_graph = build_workflow(checkpointer=checkpointer)

        for sample in BUILTIN_SAMPLES:
            base = await execute_task_lifecycle(
                compiled_graph, sample=sample, use_cache=False, scenario="baseline"
            )
            # Clear NodeCache entries created during Scenario A so Scenario B's initial run
            # starts with a cold cache (controlled, fair comparison).
            async with db_session.async_session_maker() as session:
                await session.execute(delete(NodeCache))
                await session.commit()

            opt = await execute_task_lifecycle(
                compiled_graph, sample=sample, use_cache=True, scenario="optimized"
            )
            token_savings_pct = (
                round((base["total_tokens"] - opt["total_tokens"]) / base["total_tokens"] * 100, 2)
                if base["total_tokens"] > 0
                else 0.0
            )
            per_product.append(
                {
                    "sample_id": sample["id"],
                    "title": sample["title"],
                    "baseline": base,
                    "optimized": opt,
                    "token_savings_pct": token_savings_pct,
                }
            )

    def summarize(key: str) -> dict[str, Any]:
        items = [p[key] for p in per_product]
        total_prompt = sum(i["prompt_tokens"] for i in items)
        total_completion = sum(i["completion_tokens"] for i in items)
        total_tokens = sum(i["total_tokens"] for i in items)
        total_cost = round(sum(i["total_cost_cny"] for i in items), 6)
        total_saved = sum(i["saved_tokens"] for i in items)
        total_latency = round(sum(i["latency_ms"] for i in items), 2)
        audit_triggered = sum(i["audit_loops_triggered"] for i in items)
        audit_passed_products = sum(1 for i in items if i["audit_passed"])
        cache_hits = sum(i["cache_hits"] for i in items)
        return {
            "products": len(items),
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "total_tokens": total_tokens,
            "total_cost_cny": total_cost,
            "reported_saved_tokens": total_saved,
            "cache_hits": cache_hits,
            "total_latency_ms": total_latency,
            "avg_latency_ms": round(total_latency / max(len(items), 1), 2),
            "audit_loops_triggered": audit_triggered,
            "audit_passed_products": audit_passed_products,
        }

    base_agg = summarize("baseline")
    opt_agg = summarize("optimized")
    overall_savings_pct = (
        round((base_agg["total_tokens"] - opt_agg["total_tokens"]) / base_agg["total_tokens"] * 100, 2)
        if base_agg["total_tokens"] > 0
        else 0.0
    )
    cost_savings_pct = (
        round((base_agg["total_cost_cny"] - opt_agg["total_cost_cny"]) / base_agg["total_cost_cny"] * 100, 2)
        if base_agg["total_cost_cny"] > 0
        else 0.0
    )
    latency_reduction_pct = (
        round((base_agg["total_latency_ms"] - opt_agg["total_latency_ms"]) / base_agg["total_latency_ms"] * 100, 2)
        if base_agg["total_latency_ms"] > 0
        else 0.0
    )

    report = {
        "mode": "real_llm" if use_real_llm else "mock_llm",
        "db_path": str(db_path),
        "sample_count": len(BUILTIN_SAMPLES),
        "aggregate": {
            "baseline": base_agg,
            "optimized": opt_agg,
            "token_savings_pct": overall_savings_pct,
            "cost_savings_pct": cost_savings_pct,
            "latency_reduction_pct": latency_reduction_pct,
        },
        "per_product": per_product,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def print_report(report: dict[str, Any]) -> None:
    print("\n" + "=" * 108)
    print(f"MerchFlow 10-Product Evaluation Benchmark ({report['mode']})")
    print("=" * 108)
    header = (
        f"{'ID':<10} {'Product':<22} | {'Base Tok':>9} {'Opt Tok':>9} {'Saved%':>7} | "
        f"{'Base CNY':>8} {'Opt CNY':>8} | {'Base ms':>8} {'Opt ms':>8} | {'Audit(Trig/Pass)':>16}"
    )
    print(header)
    print("-" * 108)
    for item in report["per_product"]:
        b = item["baseline"]
        o = item["optimized"]
        title = item["title"][:20]
        audit_str = f"B:{b['audit_loops_triggered']}/{int(b['audit_passed'])} O:{o['audit_loops_triggered']}/{int(o['audit_passed'])}"
        print(
            f"{item['sample_id']:<10} {title:<22} | {b['total_tokens']:>9} {o['total_tokens']:>9} "
            f"{item['token_savings_pct']:>6.1f}% | {b['total_cost_cny']:>8.4f} {o['total_cost_cny']:>8.4f} | "
            f"{b['latency_ms']:>8.1f} {o['latency_ms']:>8.1f} | {audit_str:>16}"
        )

    agg = report["aggregate"]
    ba = agg["baseline"]
    oa = agg["optimized"]
    print("-" * 108)
    print(
        f"{'TOTAL':<10} {str(report['sample_count']) + ' products':<22} | "
        f"{ba['total_tokens']:>9} {oa['total_tokens']:>9} {agg['token_savings_pct']:>6.1f}% | "
        f"{ba['total_cost_cny']:>8.4f} {oa['total_cost_cny']:>8.4f} | "
        f"{ba['total_latency_ms']:>8.1f} {oa['total_latency_ms']:>8.1f} | "
        f"Trig B:{ba['audit_loops_triggered']} O:{oa['audit_loops_triggered']}"
    )
    print("=" * 108)
    print(
        f"Summary: Token Savings = {agg['token_savings_pct']:.2f}% | "
        f"Cost Savings = {agg['cost_savings_pct']:.2f}% | "
        f"Latency Reduction = {agg['latency_reduction_pct']:.2f}% | "
        f"Cache Hits (Opt) = {oa['cache_hits']} | "
        f"Audit Passed = {oa['audit_passed_products']}/{report['sample_count']}"
    )


def main() -> None:
    args = parse_args()
    db_path = Path(args.db)
    out_path = Path(args.out)
    report = asyncio.run(run_benchmark(db_path=db_path, out_path=out_path, use_real_llm=args.real_llm))
    print_report(report)
    print(f"JSON report written to: {out_path}")


if __name__ == "__main__":
    main()
