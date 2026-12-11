"""LLM input builder and prompt reader for optimization v1 (doc/data/optimization_v1_pipeline.md section 7).

The payload carries only aggregated, code-computed facts: pacing, KPI results, pivot KPIs per dimension value, the
guardrails, the playbook text, and the historical memory rows of the same domain. No raw report rows and no personal
data go to the model (the folder passed the PII gate; pivots are aggregates). The model proposes; code computes.
"""
from __future__ import annotations

from platform_svc.common.settings import PROJECT_ROOT

from ..config import VERDICTS, OptimizationConfig
from .proposal import OUTPUT_CONTRACT, PROMPT_VERSION

PROMPTS_DIR = PROJECT_ROOT / "optimization_svc" / "prompts"
# Memory rows reach the model by domain only: no brand, company or subdomain of another campaign (owner, 2026-12-11).
MEMORY_FIELDS = ("memory_id", "domain", "market", "objective", "checkpoint_label",
                 "pacing_pct", "kpi_snapshot", "situation", "action_taken", "reasoning", "outcome", "verdict_level",
                 "planner_notes", "source")


def read_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _pivot_for_llm(pivot: dict) -> dict:
    keep = ("value", "share_of_spend", "share_of_impressions", "spend", "impressions", "ctr", "cpm", "viewability",
            "vcr", "cpcv", "vcpm", "cpa", "conversions", "index_vs_total", "line_items")
    return {"group_by": pivot["group_by"], "total": pivot["total"],
            "rows": [{k: r[k] for k in keep if k in r} for r in pivot["rows"]]}


def build_payload(task: str, ref: dict, playbook_text: str, cfg: OptimizationConfig, settings) -> dict:
    analysis = ref["analysis"]
    return {
        "task": task,
        "prompt_version": PROMPT_VERSION,
        "channel_scope": "programmatic (DV360) only in v1",
        "campaign": ref["campaign"],
        "analysis_to_date": {k: analysis[k] for k in ("as_of", "campaign", "insertion_orders", "stages",
                                                       "line_items", "guardrails", "working_well", "not_working",
                                                       "code_signal")},
        "dimension_pivots": {name: _pivot_for_llm(p) for name, p in ref["pivots"].items()},
        "dimension_highlights": ref["highlights"],
        "historical_memory": {"basis": ref["memory"]["basis"],
                              "rows": [{k: r.get(k) for k in MEMORY_FIELDS} for r in ref["memory"]["rows"]]},
        "playbook_text": playbook_text,
        "constraints": {
            "total_budget": analysis["campaign"]["budget"],
            "spend_to_date_is_fixed": analysis["campaign"]["spend_to_date"],
            "remaining_budget_to_allocate": round(analysis["campaign"]["budget"]
                                                  - analysis["campaign"]["spend_to_date"], 2),
            "days_remaining": analysis["as_of"]["days_remaining"],
            "line_item_ids": [l["line_item_id"] for l in analysis["line_items"]],
            "baseline_allocation": [{"line_item_id": l["line_item_id"], "name": l["name"],
                                     "baseline_remaining": l["remaining_budget"]} for l in analysis["line_items"]],
            "step_guideline_pct": settings.max_step_size_pct,
            "verdict_levels": list(VERDICTS),
            "reasoning_lines": [cfg.reasoning_min_lines, cfg.reasoning_max_lines],
            "new_line_items_allowed": False,
            "approval_required": True,
        },
        "output_contract": OUTPUT_CONTRACT,
    }
