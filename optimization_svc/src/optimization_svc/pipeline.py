"""Optimization pipeline and chat (doc/architecture/12 sections 7.2 and 7.3).

One daily DV360 file in. Pivot tables are written in the background. Code computes pacing, KPI index, quadrant and the
next-window envelope. The model proposes actions inside the envelope and writes the reasoning. Code assembles the plan
document, validates it, and saves the version. The reference brief (budgets, KPI targets, guardrails) comes from the
demo use case config (assumption A-OPT-01).
"""
from __future__ import annotations

import json

from platform_svc.brief import parse_brief
from platform_svc.common import ApiError, new_id, now_iso
from platform_svc.db import fetch_one
from platform_svc.llm import LLMFailed, call_llm, extract_json
from platform_svc.plan_contract import chat_schema, plan_schema, schema_errors
from platform_svc.plan_runs import NeedsReview, RunContext
from platform_svc.settings import PROJECT_ROOT
from platform_svc.usecases import reference_path

from . import mock
from .analysis import analyse
from .daily import parse_daily, pivot_channel, pivot_day, pivot_line_item, to_csv

SERVICE = "optimization"
PROMPT_VERSION = "optimization.v1"
STAGE_NAMES = [
    ("uploading", "Uploading"),
    ("extracting_data", "Extracting data"),
    ("building_pivots", "Building pivot tables"),
    ("analysing", "Analysing performance"),
    ("calling_llm", "Calling LLM"),
    ("parsing_llm_output", "Parsing LLM output"),
    ("validating", "Validating plan"),
    ("saved", "Saved"),
]
TOLERANCE = 0.5
STAGES_OK = ("planning", "launch", "early", "mid", "late", "ended")


def prepare_params(settings, body) -> dict:
    return {"window_days": body.window_days or settings.default_window_days,
            "horizon_days": body.horizon_days or settings.default_horizon_days}


def _prompt(name: str) -> str:
    return (PROJECT_ROOT / "optimization_svc" / "prompts" / name).read_text(encoding="utf-8")


def _json_safe(value):
    return json.loads(json.dumps(value, default=str))


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _campaign(brief: dict) -> dict:
    stage = brief["stage"] if brief["stage"] in STAGES_OK else None
    return {"advertiser": brief["advertiser"], "market": brief["market"], "currency": brief["currency"],
            "objective": brief["objective"], "campaign_name": brief["campaign_name"],
            "campaign_id": brief["campaign_id"], "flight_start": _iso(brief["flight_start"]),
            "flight_end": _iso(brief["flight_end"]), "flight_days": brief["flight_days"],
            "as_of_date": _iso(brief["as_of_date"]), "stage": stage}


def _kpi(brief: dict, settings) -> dict:
    largest = max(brief["line_items"], key=lambda li: li["budget"])
    return {"primary_kpi": largest["kpi_name"], "direction": largest["kpi_direction"],
            "target": largest["kpi_target"],
            "good_index_threshold": brief["good_index_threshold"] or settings.kpi_good_index}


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


def checks(plan: dict, analysis: dict, settings) -> tuple[tuple[str, str] | None, list[str], bool]:
    diagnosis = {d["line_item_id"]: d for d in analysis["diagnosis"]}
    remaining = analysis["campaign_remaining"]
    warnings: list[str] = list(analysis.get("warnings", []))
    blocking = None
    grounding_ok = True
    for action in plan["actions"]:
        diag = diagnosis.get(action["line_item_id"])
        if diag is None:
            grounding_ok = False
            blocking = blocking or ("GROUNDING_FAILED", f"action on {action['line_item_id']}, which is not in the data")
            continue
        if diag["tracking_break"] and action["action_type"] == "shift_budget":
            blocking = blocking or ("TRACKING_FIRST", f"budget move on {action['line_item_id']} while tracking is broken (G-11)")
        if action["action_type"] == "shift_budget" and abs(action["change_pct"]) > settings.max_step_size_pct + 0.01:
            blocking = blocking or ("STEP_SIZE_EXCEEDED", f"{action['action_id']} changes by {action['change_pct']}%, "
                                                          f"above {settings.max_step_size_pct:g}% (G-10)")
    if plan["budget"]["allocated"] > remaining + TOLERANCE:
        blocking = blocking or ("BUDGET_EXCEEDED", f"horizon plan {plan['budget']['allocated']:,.2f} is above the "
                                                   f"remaining budget {remaining:,.2f}")
    for g in plan["guardrails"]:
        if g["status"] == "fail":
            warnings.append(f"guardrail {g['metric']} failed: observed {g['observed_value']}")
    if plan["optimization_window"]["analysis_days"] < settings.default_window_days:
        warnings.append(f"analysis used {plan['optimization_window']['analysis_days']} days (file holds fewer than the "
                        f"requested window)")
    return blocking, warnings, grounding_ok


def _parse_and_assemble(text: str, ref: dict, provider: dict, run_id: str) -> tuple[dict | None, list[str]]:
    try:
        body = extract_json(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, [f"output is not a JSON object: {exc}"]
    plan = assemble(body, ref, provider, run_id)
    errors = schema_errors(plan_schema(), plan)
    return (plan, []) if not errors else (None, errors)


def _provider_info(result) -> dict:
    return {"name": result.provider, "model": result.model, "fallback": result.fallback}


def _payload(ctx: RunContext, task: str) -> dict:
    ref = ctx.params["reference"]
    analysis = ctx.params["analysis"]
    return {
        "task": task,
        "prompt_version": PROMPT_VERSION,
        "campaign": ref["campaign"],
        "budget": {"total": ref["total"], "currency": ref["campaign"]["currency"], "basis": ref["budget_basis"]},
        "window": analysis["window"],
        "campaign_remaining": analysis["campaign_remaining"],
        "counts": analysis["counts"],
        "diagnosis": analysis["diagnosis"],
        "envelopes": analysis["envelopes"],
        "guardrails": analysis["guardrails"],
        "observed": analysis["observed"],
        "analysed": analysis["analysed"],
        "pivots": ctx.params.get("pivot_summary", {}),
        "constraints": {"max_step_size_pct": ctx.settings.max_step_size_pct, "approval_required": True,
                        "budget_remaining": analysis["campaign_remaining"]},
        "output_contract": ("return only the plan body: actions (one per diagnosis line: action_id, line_item_id, "
                            "action_type, quadrant, to_amount, rationale), projections, layers.proposed, "
                            "layers.justified. Code sets from_amount, change_pct and the envelope."),
    }


def run_pipeline(ctx: RunContext, case: dict) -> None:
    settings = ctx.settings
    ctx.start("extracting_data", "reading the daily file")
    upload = fetch_one(ctx.engine, "SELECT * FROM uploads WHERE upload_id = :u", {"u": ctx.upload_id})
    daily = parse_daily(ctx.read(upload["storage_uri"]))
    ref_file = reference_path(case)
    if ref_file is None or not ref_file.exists():
        raise ApiError(404, "NOT_FOUND", "the reference brief for this use case is not available on the server")
    brief = parse_brief(ref_file.read_bytes())
    ctx.done("extracting_data", f"{len(daily['rows'])} data rows, {daily['footer_rows_skipped']} footer rows skipped; "
                                f"reference brief {ref_file.name}")

    ctx.start("building_pivots", "line item, day and channel pivots")
    rows = daily["rows"]
    pivots = {"pivot_line_item": pivot_line_item(rows), "pivot_day": pivot_day(rows),
              "pivot_channel": pivot_channel(rows)}
    pivot_meta = []
    for name, records in pivots.items():
        uri = ctx.write_output(f"{name}.csv", to_csv(records))
        pivot_meta.append({"name": name, "file_name": f"{name}.csv", "row_count": len(records), "storage_uri": uri})
    ctx.update_params({"pivots": pivot_meta, "pivot_summary": {
        "line_item": pivots["pivot_line_item"], "channel": pivots["pivot_channel"],
        "day": pivots["pivot_day"][-15:]}})
    ctx.done("building_pivots", f"{len(pivots['pivot_line_item'])} line items, {len(pivots['pivot_day'])} days, "
                                f"{len(pivots['pivot_channel'])} channel types")

    ctx.start("analysing", "pacing, KPI index, quadrant, envelope")
    analysis = analyse(rows, brief, ctx.params["window_days"], ctx.params["horizon_days"], settings,
                       upload["filename"], daily["footer_rows_skipped"])
    reference = {
        "campaign": _campaign(brief), "total": brief["total_budget"], "budget_basis": brief["budget_basis"]
        or "not stated in the brief", "kpi": _kpi(brief, settings),
        "source_upload": {"upload_id": upload["upload_id"], "filename": upload["filename"],
                          "sha256": upload["sha256"], "dataset_id": case["dataset_id"]},
        "source_files": [upload["filename"], ref_file.name],
    }
    ctx.update_params({"reference": _json_safe(reference), "analysis": _json_safe(analysis)})
    ctx.done("analysing", f"quadrants {analysis['counts']}; campaign remaining "
                          f"{analysis['campaign_remaining']:,.2f} {brief['currency']}")

    system = _prompt("optimization_plan.md")
    payload = _payload(ctx, "optimization_plan")
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    ctx.start("calling_llm", f"provider {settings.llm_provider}")
    try:
        result = call_llm(settings, system, user_text, mock.respond, "optimization_plan")
    except LLMFailed as exc:
        ctx.record_llm("optimization_plan", PROMPT_VERSION, system, user_text, failure=exc)
        raise
    ctx.record_llm("optimization_plan", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, {result.latency_ms} ms")

    ctx.start("parsing_llm_output", "checking JSON and the plan schema")
    provider = _provider_info(result)
    plan, errors = _parse_and_assemble(result.text, _ref_for_assemble(ctx), provider, ctx.run_id)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected plan body as one JSON object only.")
        result2 = call_llm(settings, system, repair, mock.respond, "optimization_plan")
        ctx.record_llm("optimization_plan", PROMPT_VERSION, system, repair, result=result2, output_text=result2.text)
        result, provider = result2, _provider_info(result2)
        plan, errors = _parse_and_assemble(result2.text, _ref_for_assemble(ctx), provider, ctx.run_id)
        if errors:
            ctx.failed("parsing_llm_output", "; ".join(errors[:3]))
            raise NeedsReview("LLM_INVALID_OUTPUT", "the model output did not match the plan contract after one repair")
    ctx.done("parsing_llm_output", f"{len(plan['actions'])} actions")

    ctx.start("validating", "step size, tracking first, budget, identifiers")
    blocking, warnings, grounding_ok = checks(plan, ctx.params["analysis"], settings)
    validation = {"schema_valid": True, "budget_check": blocking is None or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": grounding_ok, "warnings": warnings}
    valid = blocking is None and grounding_ok
    version = ctx.save_version(plan, valid=valid, validation=validation)
    if not valid:
        message = blocking[1] if blocking else "grounding failed"
        ctx.failed("validating", message)
        raise NeedsReview(blocking[0] if blocking else "GROUNDING_FAILED", message)
    ctx.done("validating", f"{len(warnings)} warning(s)")
    ctx.start("saved", f"plan v{version}")
    ctx.done("saved", f"plan v{version} stored")
    ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model, fallback=result.fallback)
    ctx.audit("plan_generated", "run", ctx.run_id, {"version": version, "provider": result.provider,
                                                     "fallback": result.fallback})


def _ref_for_assemble(ctx: RunContext) -> dict:
    """Reference facts plus the analysis, as stored at run start (the same source for first plan and chat)."""
    ref = dict(ctx.params["reference"])
    ref["analysis"] = ctx.params["analysis"]
    return ref


def run_chat(ctx: RunContext, case: dict, message: str, history: list[dict], current: dict) -> dict:
    settings = ctx.settings
    system = _prompt("optimization_chat.md")
    payload = _payload(ctx, "optimization_chat")
    payload["user_message"] = message
    payload["history"] = history
    payload["current_plan"] = {
        "version": current["plan_meta"]["version"],
        "summary": current["layers"]["proposed"]["summary"],
        "actions": current["actions"],
        "justified": current["layers"]["justified"],
    }
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    try:
        result = call_llm(settings, system, user_text, mock.respond, "optimization_chat")
    except LLMFailed as exc:
        ctx.record_llm("optimization_chat", PROMPT_VERSION, system, user_text, failure=exc)
        raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
    ctx.record_llm("optimization_chat", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    current_version = current["plan_meta"]["version"]
    try:
        answer = extract_json(result.text)
        errors = schema_errors(chat_schema(), answer)
    except (ValueError, json.JSONDecodeError):
        errors = ["not JSON"]
    if errors:
        return {"reply": "The answer could not be used, so the plan is unchanged. Please ask again in other words.",
                "layers": {"observed": [], "analysed": [], "proposed": [], "justified": []},
                "regenerated": False, "plan_version": current_version, "warnings": ["invalid_chat_output"]}
    layers = answer["layers"]
    if not answer["regenerate_plan"]:
        return {"reply": answer["reply"], "layers": layers, "regenerated": False,
                "plan_version": current_version, "warnings": []}
    plan, errors = _parse_and_assemble(json.dumps(answer["plan"]), _ref_for_assemble(ctx), _provider_info(result),
                                       ctx.run_id)
    if plan is None:
        return {"reply": answer["reply"] + " (The new plan failed validation; the previous version stays current.)",
                "layers": layers, "regenerated": False, "plan_version": current_version, "warnings": errors[:3]}
    blocking, warnings, grounding_ok = checks(plan, ctx.params["analysis"], settings)
    valid = blocking is None and grounding_ok
    validation = {"schema_valid": True, "budget_check": blocking is None or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": grounding_ok, "warnings": warnings}
    version = ctx.save_version(plan, valid=valid, validation=validation, change_request=message[:200],
                               parent_version=current_version)
    if valid:
        ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model,
                       fallback=result.fallback)
    else:
        ctx.set_status("needs_review", error_code=blocking[0] if blocking else "GROUNDING_FAILED",
                       error_message=blocking[1] if blocking else "grounding failed")
    return {"reply": answer["reply"], "layers": layers, "regenerated": True, "plan_version": version,
            "warnings": (warnings + ([blocking[1]] if blocking else []))[:6]}
