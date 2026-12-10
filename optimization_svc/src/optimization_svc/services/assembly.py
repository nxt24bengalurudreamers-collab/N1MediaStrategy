"""Plan assembly: code wraps the model's body in the plan document and checks it against the plan schema.

The model returns insertion_orders (with line items), actions (line, type, target amount), projections and the
proposed and justified layers. Code sets the from amounts, the change percent, the envelope, the budget totals, the
observed and analysed layers (including the KPI totals from the KPI engine) and the validation block.
See doc/data/plan_json_contract_v1.md and doc/data/optimization_campaign_folder_v1.md section 5.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import new_id, now_iso
from platform_svc.llm import extract_json
from platform_svc.schemas.plan_contract import plan_schema, schema_errors

from ..models.constants import PROMPT_VERSION, STAGES_OK, TOLERANCE


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def objective_code(objective: str) -> str:
    """The plan schema objective code: awareness, consideration, conversion, leadgen, appinstalls or videoviews."""
    return "".join(ch for ch in objective.lower() if ch.isalnum())


def campaign_facts(brief: dict) -> dict:
    stage = brief["stage"] if brief["stage"] in STAGES_OK else None
    return {"advertiser": brief["advertiser"], "market": brief["market"], "currency": brief["currency"],
            "objective": objective_code(brief["objective"]), "campaign_name": brief["campaign_name"],
            "campaign_id": brief["campaign_id"], "flight_start": _iso(brief["flight_start"]),
            "flight_end": _iso(brief["flight_end"]), "flight_days": brief["flight_days"],
            "as_of_date": _iso(brief["as_of_date"]), "stage": stage}


def kpi_facts(brief: dict, settings) -> dict:
    """The primary KPI is the one on the line with the largest budget."""
    largest = max(brief["line_items"], key=lambda li: li["budget"])
    return {"primary_kpi": largest["kpi_name"], "direction": largest["kpi_direction"],
            "target": largest["kpi_target"],
            "good_index_threshold": brief["good_index_threshold"] or settings.kpi_good_index}


def brief_insertion_orders(brief: dict) -> list[dict]:
    """The brief's insertion orders with their line items: the structure the proposal must follow."""
    lines_by_io: dict[str, list[dict]] = {}
    for li in brief["line_items"]:
        lines_by_io.setdefault(li["io_id"], []).append({
            "line_item_id": li["line_item_id"], "name": li["name"], "channel": li["channel"], "type": li["type"],
            "budget": li["budget"], "kpi_name": li["kpi_name"], "kpi_target": li["kpi_target"],
            "kpi_direction": li["kpi_direction"], "frequency_cap_per_week": li.get("frequency_cap_per_week")})
    return [{"io_id": io["io_id"], "name": io["name"], "budget": io["budget"], "pacing": io["pacing"],
             "line_items": lines_by_io.get(io["io_id"], [])} for io in brief["ios"]]


def build_reference(brief: dict, upload: dict, case: dict, source_files: list[str], settings,
                    kpi_calculations: list[dict] | None = None) -> dict:
    """Reference facts stored at run start. The same facts feed the first plan and every chat regeneration."""
    return {
        "campaign": campaign_facts(brief), "total": brief["total_budget"],
        "budget_basis": brief["budget_basis"] or "not stated in the brief",
        "kpi": kpi_facts(brief, settings),
        "insertion_orders": brief_insertion_orders(brief),
        "kpi_calculations": kpi_calculations or [],
        "source_upload": {"upload_id": upload["upload_id"], "filename": upload["filename"],
                          "sha256": upload["sha256"], "dataset_id": case["dataset_id"]},
        "source_files": source_files,
    }


def assembly_reference(params: dict) -> dict:
    """Reference facts plus the analysis, as stored at run start."""
    ref = dict(params["reference"])
    ref["analysis"] = params["analysis"]
    return ref


def provider_info(result) -> dict:
    return {"name": result.provider, "model": result.model, "fallback": result.fallback}


def reconcile_insertion_orders(orders, actions: list[dict], ref: dict, window: dict) -> list[dict] | None:
    """The model proposes the structure; code sets the amounts and dates (D-008, D-033).

    Each action line takes its horizon amount from the action. A line the model left out is added from the brief's
    structure. Lines with no action are dropped (PROP- lines keep their amount). An insertion order's budget is the sum
    of its lines, and every line carries the horizon dates. Returns None when there are no orders.
    """
    if not orders and not actions:
        return None
    brief_lines: dict[str, tuple[dict, dict]] = {}
    for io in ref.get("insertion_orders", []):
        for li in io["line_items"]:
            brief_lines[li["line_item_id"]] = (io, li)
    model_io_of: dict[str, dict] = {}
    model_orders: dict[str, dict] = {}
    for io in orders or []:
        model_orders[io["io_id"]] = io
        for li in io.get("line_items") or []:
            model_io_of.setdefault(li.get("line_item_id"), io)
    result: dict[str, dict] = {}
    for action in actions:
        line_id = action["line_item_id"]
        amount = round(action["to_amount"], 2)
        status = "resized" if abs(action["to_amount"] - action["from_amount"]) > 0.005 else "existing"
        io = model_io_of.get(line_id)
        if io is None and line_id in brief_lines:
            io = brief_lines[line_id][0]
        if io is None:
            continue
        target = result.setdefault(io["io_id"], {"io_id": io["io_id"], "name": io.get("name") or io["io_id"],
                                                  "pacing": io.get("pacing", "even"), "line_items": []})
        source = None
        for candidate in (model_orders.get(io["io_id"], {}).get("line_items") or []):
            if candidate.get("line_item_id") == line_id:
                source = candidate
                break
        base = dict(source or {})
        if source is None and line_id in brief_lines:
            _, brief_line = brief_lines[line_id]
            base = {"line_item_id": line_id, "name": brief_line["name"], "channel": brief_line["channel"],
                    "platform": "DV360", "type": brief_line["type"],
                    "kpi": {"name": brief_line["kpi_name"], "target": brief_line["kpi_target"],
                            "direction": brief_line["kpi_direction"]},
                    "frequency_cap_per_week": brief_line.get("frequency_cap_per_week"), "basis": "brief"}
        base.update({"line_item_id": line_id, "budget": amount, "status": status,
                     "start_date": window["horizon_start"], "end_date": window["horizon_end"]})
        base.setdefault("platform", "DV360")
        base.setdefault("basis", "brief")
        target["line_items"].append(base)
    # Lines without an action carry no amount: they are not part of the plan (the actions set the money).
    out = []
    for io in result.values():
        if not io["line_items"]:
            continue
        io["budget"] = round(sum(li["budget"] for li in io["line_items"]), 2)
        io["status"] = "resized" if any(li["status"] == "resized" for li in io["line_items"]) else "existing"
        out.append(io)
    return out or None

def assemble(body: dict, ref: dict, provider: dict, run_id: str) -> dict:
    analysis = ref["analysis"]
    envelopes = analysis["envelopes"]
    remaining = analysis["campaign_remaining"]
    actions = []
    seen_lines: set[str] = set()
    for raw in body.get("actions") or []:
        if raw.get("line_item_id") in seen_lines:
            continue  # one action per line: a repeated line would count its budget twice
        seen_lines.add(raw.get("line_item_id"))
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
    insertion_orders = reconcile_insertion_orders(body.get("insertion_orders"), actions, ref, window)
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
        "insertion_orders": insertion_orders if insertion_orders else None,
        "optimization_window": {
            "analysis_start": window["analysis_start"], "analysis_end": window["analysis_end"],
            "analysis_days": window["analysis_days"], "horizon_start": window["horizon_start"],
            "horizon_end": window["horizon_end"], "horizon_days": window["horizon_days"]},
        "diagnosis": analysis["diagnosis"],
        "actions": actions,
        "guardrails": analysis["guardrails"],
        "projections": body.get("projections") or [],
        "layers": {"observed": {"source_files": ref["source_files"], "items": analysis["observed"]},
                   "analysed": {"calculations": analysis["analysed"] + ref.get("kpi_calculations", [])},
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
