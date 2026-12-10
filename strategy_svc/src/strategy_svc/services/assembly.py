"""Assemble the full plan document from the model's body and the code-made reference (decision D-033).

The model returns only the plan body. Code adds the envelope (plan_meta, campaign, budget, kpi, guardrails, layers
observed and analysed, validation) and checks the result against plan_schema_v1.json.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import new_id, now_iso
from platform_svc.llm import extract_json
from platform_svc.schemas.plan_contract import plan_schema, schema_errors

from ..models.constants import PROMPT_VERSION, TOLERANCE


def assemble(body: dict, ref: dict, provider: dict, run_id: str) -> dict:
    total = ref["_total"]
    channel_split = body.get("channel_split")
    insertion_orders = body.get("insertion_orders")
    layers = body.get("layers") or {}
    allocated = round(sum(c.get("amount", 0) for c in channel_split), 2) if isinstance(channel_split, list) else 0
    return {
        "schema_version": "plan.v1",
        "use_case": "strategy",
        "plan_meta": {
            "plan_id": new_id("pln"), "run_id": run_id, "version": 1, "parent_version": None,
            "change_request": None, "created_at": now_iso(),
            "provider": {"name": provider["name"], "model": provider["model"], "fallback": bool(provider["fallback"]),
                         "prompt_version": PROMPT_VERSION},
            "source_upload": ref["source_upload"],
        },
        "campaign": ref["campaign"],
        "budget": {"total": total, "currency": ref["campaign"]["currency"], "basis": ref["budget_basis"],
                   "allocated": allocated, "unallocated": round(total - allocated, 2),
                   "within_budget": allocated <= total + TOLERANCE},
        "kpi": ref["kpi"],
        "channel_split": channel_split,
        "insertion_orders": insertion_orders,
        "optimization_window": None,
        "diagnosis": None,
        "actions": None,
        "guardrails": ref["guardrails"],
        "projections": body.get("projections"),
        "layers": {"observed": ref["layers"]["observed"], "analysed": ref["layers"]["analysed"],
                   "proposed": layers.get("proposed"), "justified": layers.get("justified")},
        "validation": {"schema_valid": False, "budget_check": False, "grounding_check": False, "warnings": [],
                       "checked_by": "code"},
    }


def parse_and_assemble(text: str, ref: dict, provider: dict, run_id: str) -> tuple[dict | None, list[str]]:
    try:
        body = extract_json(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, [f"output is not a JSON object: {exc}"]
    plan = assemble(body, ref, provider, run_id)
    errors = schema_errors(plan_schema(), plan)
    return (plan, []) if not errors else (None, errors)


def provider_info(result) -> dict:
    return {"name": result.provider, "model": result.model, "fallback": result.fallback}
