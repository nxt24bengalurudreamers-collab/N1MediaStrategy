"""Plan assembly: code wraps the model's body in the plan document and checks it against the plan schema.

The model returns actions (line, type, target amount), projections and the proposed and justified layers. Code sets
the from amounts, the change percent, the envelope, the budget totals, the observed and analysed layers and the
validation block. See doc/data/plan_json_contract_v1.md.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import new_id, now_iso
from platform_svc.llm import extract_json
from platform_svc.schemas.plan_contract import plan_schema, schema_errors

from ..models.constants import PROMPT_VERSION, STAGES_OK, TOLERANCE


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def campaign_facts(brief: dict) -> dict:
    stage = brief["stage"] if brief["stage"] in STAGES_OK else None
    return {"advertiser": brief["advertiser"], "market": brief["market"], "currency": brief["currency"],
            "objective": brief["objective"], "campaign_name": brief["campaign_name"],
            "campaign_id": brief["campaign_id"], "flight_start": _iso(brief["flight_start"]),
            "flight_end": _iso(brief["flight_end"]), "flight_days": brief["flight_days"],
            "as_of_date": _iso(brief["as_of_date"]), "stage": stage}


def kpi_facts(brief: dict, settings) -> dict:
    """The primary KPI is the one on the line with the largest budget."""
    largest = max(brief["line_items"], key=lambda li: li["budget"])
    return {"primary_kpi": largest["kpi_name"], "direction": largest["kpi_direction"],
            "target": largest["kpi_target"],
            "good_index_threshold": brief["good_index_threshold"] or settings.kpi_good_index}


def build_reference(brief: dict, upload: dict, case: dict, reference_name: str, settings) -> dict:
    """Reference facts stored at run start. The same facts feed the first plan and every chat regeneration."""
    return {
        "campaign": campaign_facts(brief), "total": brief["total_budget"],
        "budget_basis": brief["budget_basis"] or "not stated in the brief",
        "kpi": kpi_facts(brief, settings),
        "source_upload": {"upload_id": upload["upload_id"], "filename": upload["filename"],
                          "sha256": upload["sha256"], "dataset_id": case["dataset_id"]},
        "source_files": [upload["filename"], reference_name],
    }


def assembly_reference(params: dict) -> dict:
    """Reference facts plus the analysis, as stored at run start."""
    ref = dict(params["reference"])
    ref["analysis"] = params["analysis"]
    return ref


def provider_info(result) -> dict:
    return {"name": result.provider, "model": result.model, "fallback": result.fallback}


def assemble(body: dict, ref: dict, provider: dict, run_id: str) -> dict:
    analysis = ref["analysis"]
    envelopes = analysis["envelopes"]
    remaining = analysis["campaign_remaining"]
    actions = []
    for raw in body.get("actions") or []:
        env = envelopes.get(raw.get("line_item_id"))
        from_amount = env["from"] if env else raw.get("from_amount", 0)
        to_amount = round(float(raw.get("to_amount", 0)), 2)
        change = round((to_amount - from_amount) / from_amount * 100, 2) if from_amount else 0.0
        actions.append({"action_id": raw.get("action_id"), "line_item_id": raw.get("line_item_id"),
                        "action_type": raw.get("action_type"), "quadrant": raw.get("quadrant", "not_classified"),
                        "from_amount": round(from_amount, 2), "to_amount": to_amount, "change_pct": change,
                        "rationale": raw.get("rationale", ""), "approval_required": True})
    allocated = round(sum(a["to_amount"] for a in actions), 2)
    window = analysis["window"]
    layers = body.get("layers") or {}
    return {
        "schema_version": "plan.v1",
        "use_case": "optimization",
        "plan_meta": {
            "plan_id": new_id("pln"), "run_id": run_id, "version": 1, "parent_version": None,
            "change_request": None, "created_at": now_iso(),
            "provider": {"name": provider["name"], "model": provider["model"], "fallback": bool(provider["fallback"]),
                         "prompt_version": PROMPT_VERSION},
            "source_upload": ref["source_upload"],
        },
        "campaign": ref["campaign"],
        "budget": {"total": ref["total"],
                   "currency": ref["campaign"]["currency"], "basis": ref["budget_basis"],
                   "allocated": allocated, "unallocated": round(remaining - allocated, 2),
                   "within_budget": allocated <= remaining + TOLERANCE},
        "kpi": ref["kpi"],
        "channel_split": None,
        "insertion_orders": None,
        "optimization_window": {
            "analysis_start": window["analysis_start"], "analysis_end": window["analysis_end"],
            "analysis_days": window["analysis_days"], "horizon_start": window["horizon_start"],
            "horizon_end": window["horizon_end"], "horizon_days": window["horizon_days"]},
        "diagnosis": analysis["diagnosis"],
        "actions": actions,
        "guardrails": analysis["guardrails"],
        "projections": body.get("projections") or [],
        "layers": {"observed": {"source_files": ref["source_files"], "items": analysis["observed"]},
                   "analysed": {"calculations": analysis["analysed"]},
                   "proposed": layers.get("proposed"), "justified": layers.get("justified")},
        "validation": {"schema_valid": False, "budget_check": False, "grounding_check": False, "warnings": [],
                       "checked_by": "code"},
    }


def parse_and_assemble(text: str, ref: dict, provider: dict, run_id: str) -> tuple[dict | None, list[str]]:
    """Parse the model text, assemble the plan and check it against the schema. Returns (plan, errors)."""
    try:
        body = extract_json(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, [f"output is not a JSON object: {exc}"]
    plan = assemble(body, ref, provider, run_id)
    errors = schema_errors(plan_schema(), plan)
    return (plan, []) if not errors else (None, errors)
