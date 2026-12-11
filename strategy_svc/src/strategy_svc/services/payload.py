"""Payloads sent to the model, and the prompt text they go with (prompts/ folder; doc/data/strategy_brief_refinement_v1.md).

The plan payload carries the cell-addressed brief text, the code-read profile, the whole playbook and the memory rows.
The chat payload adds the current plan, the recent history and the planner's message.
"""
from __future__ import annotations

from platform_svc.common.settings import PROJECT_ROOT

from ..ml.tool import for_prompt as ml_for_prompt
from ..models.constants import PROMPT_VERSION
from .config import StrategyConfig

PROMPTS_DIR = PROJECT_ROOT / "strategy_svc" / "prompts"


def prompt_text(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _memory_for_prompt(campaigns: list[dict]) -> list[dict]:
    keep = ("campaign_id", "company_name", "brand_name", "domain", "subdomain", "market", "objective", "start_date",
            "end_date", "duration_days", "total_budget", "currency", "allocation_matrix_pct", "top_kpis",
            "kpi_results", "learnings")
    return [{k: c.get(k) for k in keep} for c in campaigns]


def plan_payload(ref: dict, brief_text: str, playbook_text: str, cfg: StrategyConfig) -> dict:
    return {
        "task": "strategy_plan",
        "prompt_version": PROMPT_VERSION,
        "matrix_definition": {"channels": list(cfg.channels), "funnel_stages": list(cfg.stages),
                              "insertion_order_keys": cfg.io_keys, "total_keys": cfg.total_keys,
                              "line_items_per_insertion_order": cfg.lines_per_io},
        "brief_file": ref["source_upload"]["filename"],
        "brief_profile_read_by_code": {k: v for k, v in ref["profile"].items() if k != "sources"},
        "brief_profile_cells": ref["profile"]["sources"],
        "total_budget": ref["total_budget"],
        "media_brief_text": brief_text,
        "playbook": {"file": ref["playbook"]["file"], "text": playbook_text},
        "historical_memory": {"match_basis": ref["memory"]["basis"], "domains": ref["memory"]["domains"],
                              "benchmark_computed_by_code": ref["memory"].get("benchmark"),
                              "campaigns": _memory_for_prompt(ref["memory"]["campaigns"])},
        "ml_timing_forecast": ml_for_prompt(ref.get("ml_forecast") or {"status": "not_run",
                                                                         "reason": "run made before the ML step"}),
        "output_contract": "Return one JSON object with the keys shown in the system prompt. No line items and no "
                           "brief cell changes in this answer. Percentages only; code computes every amount.",
    }


def line_items_payload(ref: dict, brief_text: str, playbook_text: str, cfg: StrategyConfig, body: dict,
                       preview: dict, previous: list[dict] | None = None) -> dict:
    """Second call: one slot per line item of every insertion order, with the decided percent and budget."""
    slots = [{"io_key": key, "slot": n + 1, "io_share_of_total_pct": preview[key]["pct"],
              "io_budget": preview[key]["budget"]}
             for key in cfg.io_keys for n in range(cfg.lines_per_io)]
    payload = {
        "task": "strategy_line_items",
        "prompt_version": PROMPT_VERSION,
        "brief_profile_read_by_code": {k: v for k, v in ref["profile"].items() if k != "sources"},
        "total_budget": ref["total_budget"],
        "media_brief_text": brief_text,
        "insertion_orders": [{"io_key": key, "share_of_total_pct": preview[key]["pct"],
                              "budget": preview[key]["budget"],
                              "why_this_order": (body.get("matrix_justification") or {}).get(key)}
                             for key in cfg.io_keys],
        "slots_to_fill": slots,
        "plan_summary": ((body.get("layers") or {}).get("proposed") or {}).get("summary"),
        "playbook": {"file": ref["playbook"]["file"], "text": playbook_text},
        "historical_memory": {"campaigns": [{k: c.get(k) for k in ("campaign_id", "brand_name", "subdomain",
                                                                    "objective", "kpi_results", "learnings")}
                                            for c in ref["memory"]["campaigns"]]},
        "output_contract": f"Return {{\"line_items\": [...]}} with exactly {len(slots)} items, one per slot, in "
                           "slot order.",
    }
    if previous:
        payload["previous_line_items"] = previous
    return payload


def brief_changes_payload(ref: dict, brief_text: str, cfg: StrategyConfig, body: dict, preview: dict,
                          client_split: dict, previous: list[dict] | None = None) -> dict:
    """Third call: the brief cells that change so the brief matches the decided matrix."""
    split = {c: round(sum(preview[f"{c}_{s}"]["pct"] for s in cfg.stages), 2) for c in cfg.channels}
    budgets = {c: round(sum(preview[f"{c}_{s}"]["budget"] for s in cfg.stages), 2) for c in cfg.channels}
    just = body.get("matrix_justification") or {}
    payload = {
        "task": "strategy_brief_changes",
        "prompt_version": PROMPT_VERSION,
        "brief_profile_read_by_code": {k: v for k, v in ref["profile"].items() if k != "sources"},
        "total_budget": ref["total_budget"],
        "total_budget_cell": ref["profile"]["sources"].get("total_budget"),
        "media_brief_text": brief_text,
        "client_split_pct": {c: client_split.get(c, 0) for c in cfg.channels},
        "plan_split_pct": split,
        "plan_channel_budgets": budgets,
        "plan_matrix": {c: {s: preview[f"{c}_{s}"] for s in cfg.stages} for c in cfg.channels},
        "plan_reasoning": {"summary": ((body.get("layers") or {}).get("proposed") or {}).get("summary"),
                           **{k: just.get(k) for k in cfg.total_keys}},
        "historical_memory": {"campaigns": [{k: c.get(k) for k in ("campaign_id", "brand_name", "kpi_results",
                                                                    "learnings")}
                                            for c in ref["memory"]["campaigns"]]},
        "output_contract": "Return {\"cell_changes\": [...]}.",
    }
    if previous:
        payload["previous_cell_changes"] = previous
    return payload


def current_plan_for_prompt(plan: dict) -> dict:
    return {
        "version": plan["plan_meta"]["version"],
        "split_journey": plan["split_journey"],
        "matrix_pct": plan["matrix"]["pct"],
        "matrix_budget": plan["matrix"]["budget"],
        "matrix_justification": {e["element"]: e["justification"] for e in plan["matrix_explanations"]},
        "line_items": [{k: li[k] for k in ("io_key", "name", "geography", "device", "creative", "share_of_io_pct",
                                           "budget", "kpi", "justification")}
                       for io in plan["insertion_orders"] for li in io["line_items"]],
        "cell_changes": [{k: c[k] for k in ("sheet", "cell", "old_value", "new_value", "reasoning")}
                         for c in plan["refined_brief"]["cell_changes"]],
        "projections": plan.get("projections"),
        "timing": (plan.get("timing") or {}).get("recommendation"),
        "layers": {"proposed": plan["layers"]["proposed"], "justified": plan["layers"]["justified"]},
    }


def chat_payload(ref: dict, brief_text: str, playbook_text: str, cfg: StrategyConfig, message: str,
                 history: list[dict], current: dict) -> dict:
    payload = plan_payload(ref, brief_text, playbook_text, cfg)
    payload["task"] = "strategy_chat"
    payload["current_plan"] = current_plan_for_prompt(current)
    payload["history"] = history
    payload["user_message"] = message
    payload["output_contract"] = ("Return {reply, layers, regenerate_plan, plan}. plan is the strategy_plan.v2 body "
                                  "without line items and cell changes when regenerate_plan is true, else null. "
                                  "Code regenerates the line items and the brief changes for the new matrix.")
    return payload
