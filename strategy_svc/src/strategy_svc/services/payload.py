"""Payloads sent to the model, and the prompt text they go with (prompts/ folder; decision D-033).

The base payload carries the brief facts, observed and analysed items and the priors. The chat payload adds the
planner's message, the recent history and the current plan version.
"""
from __future__ import annotations

from platform_svc.common.settings import PROJECT_ROOT

from ..models.constants import PROMPT_VERSION

PROMPTS_DIR = PROJECT_ROOT / "strategy_svc" / "prompts"


def prompt_text(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def base_payload(ctx, task: str) -> dict:
    p = ctx.params
    brief = p["brief"]
    return {
        "task": task,
        "prompt_version": PROMPT_VERSION,
        "campaign": p["reference"]["campaign"],
        "budget": {"total": brief["total_budget"], "currency": brief["currency"], "basis": p["reference"]["budget_basis"]},
        "ios": [{"io_id": io["io_id"], "name": io["name"], "budget": io["budget"], "pacing": io["pacing"]}
                for io in brief["ios"]],
        "line_items": [{"line_item_id": li["line_item_id"], "name": li["name"], "io_id": li["io_id"],
                        "type": li["type"], "channel": li["channel"], "budget": li["budget"],
                        "kpi": {"name": li["kpi_name"], "target": li["kpi_target"], "direction": li["kpi_direction"]},
                        "frequency_cap_per_week": li["frequency_cap_per_week"]} for li in brief["line_items"]],
        "guardrails": p["reference"]["guardrails"],
        "priors": p["priors"],
        "observed": p["reference"]["layers"]["observed"]["items"],
        "analysed": p["reference"]["layers"]["analysed"]["calculations"],
        "source_files": p["reference"]["layers"]["observed"]["source_files"],
        "output_contract": "return only the plan body: channel_split, insertion_orders, projections, layers.proposed, "
                           "layers.justified. Code adds campaign, budget, kpi, guardrails, observed and analysed.",
    }


def chat_payload(ctx, message: str, history: list[dict], current: dict) -> dict:
    payload = base_payload(ctx, "strategy_chat")
    payload["user_message"] = message
    payload["history"] = history
    payload["current_shares"] = {e["channel"]: e["share_pct"] for e in current["channel_split"]}
    payload["current_plan"] = {
        "version": current["plan_meta"]["version"],
        "summary": current["layers"]["proposed"]["summary"],
        "channel_split": current["channel_split"],
        "insertion_orders": [{"io_id": io["io_id"], "name": io["name"], "budget": io["budget"]}
                             for io in current["insertion_orders"]],
        "highlights": current["layers"]["proposed"]["highlights"],
        "justified": current["layers"]["justified"],
    }
    payload["output_contract"] = ("reply, layers, regenerate_plan, and plan as the plan body (channel_split, "
                                  "insertion_orders, projections, layers.proposed, layers.justified) when regenerating")
    return payload
