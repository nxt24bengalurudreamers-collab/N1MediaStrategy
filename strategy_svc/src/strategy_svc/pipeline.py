"""Strategy pipeline and chat (doc/architecture/12 sections 7.1 and 7.3).

Division of work (decision D-033): code reads the brief, computes observed and analysed layers, and assembles the
full plan document. The model returns only the plan body (channel split, insertion orders, projections, proposed
and justified layers). The assembled document is validated against plan_schema_v1.json, then checked for budget,
dates and identifiers before a version is saved.
"""
from __future__ import annotations

import datetime as dt
import json

from platform_svc.brief import parse_brief
from platform_svc.common import ApiError, new_id, now_iso
from platform_svc.db import fetch_one
from platform_svc.llm import LLMFailed, call_llm, extract_json
from platform_svc.plan_contract import chat_schema, plan_schema, schema_errors
from platform_svc.plan_runs import NeedsReview, RunContext
from platform_svc.settings import PROJECT_ROOT

from . import mock

SERVICE = "strategy"
PROMPT_VERSION = "strategy.v1"
STAGE_NAMES = [
    ("uploading", "Uploading"),
    ("extracting_text", "Extracting text"),
    ("calling_llm", "Calling LLM"),
    ("parsing_llm_output", "Parsing LLM output"),
    ("validating", "Validating plan"),
    ("saved", "Saved"),
]
CHANNELS = ("social", "programmatic", "search")
STAGES_OK = ("planning", "launch", "early", "mid", "late", "ended")
TOLERANCE = 0.5


def _prompt(name: str) -> str:
    return (PROJECT_ROOT / "strategy_svc" / "prompts" / name).read_text(encoding="utf-8")


def _iso(value):
    return value.isoformat() if isinstance(value, (dt.date, dt.datetime)) else value


def _json_safe(value):
    return json.loads(json.dumps(value, default=str))


def _observed_analysed(brief: dict, priors: dict, filename: str) -> tuple[list[dict], list[dict]]:
    """Observed facts with their source cells, and analysed calculations made by code."""
    src = brief["sources"]
    cur = brief["currency"]
    observed = [
        {"id": "O-01", "label": "Total budget", "value": brief["total_budget"], "unit": cur, "source": src["total_budget"]},
        {"id": "O-02", "label": "Currency", "value": cur, "unit": "code", "source": src["total_budget"]},
        {"id": "O-03", "label": "Flight start", "value": _iso(brief["flight_start"]), "unit": "date", "source": src["flight_start"]},
        {"id": "O-04", "label": "Flight end", "value": _iso(brief["flight_end"]), "unit": "date", "source": src["flight_end"]},
        {"id": "O-05", "label": "Flight days", "value": brief["flight_days"], "unit": "days", "source": src["flight_days"]},
        {"id": "O-06", "label": "Objective", "value": brief["objective"], "unit": "text", "source": src["objective"]},
    ]
    n = 7
    io_ids, line_ids, kpi_ids = [], [], []
    for io in brief["ios"]:
        observed.append({"id": f"O-{n:02d}", "label": f"IO budget {io['io_id']} ({io['name']})", "value": io["budget"],
                         "unit": cur, "source": io["source"]})
        io_ids.append(f"O-{n:02d}")
        n += 1
    for li in brief["line_items"]:
        observed.append({"id": f"O-{n:02d}", "label": f"Line budget {li['line_item_id']} ({li['name']})",
                         "value": li["budget"], "unit": cur, "source": li["source"]})
        line_ids.append(f"O-{n:02d}")
        n += 1
        observed.append({"id": f"O-{n:02d}", "label": f"KPI target {li['line_item_id']} ({li['kpi_name']}, "
                                                        f"{li['kpi_direction'].replace('_', ' ')})",
                         "value": li["kpi_target"], "unit": li["kpi_name"], "source": li["source"]})
        kpi_ids.append(f"O-{n:02d}")
        n += 1
    for g in brief["guardrails"]:
        observed.append({"id": f"O-{n:02d}", "label": f"Guardrail {g['metric']}", "value": g["threshold"],
                         "unit": "fraction", "source": g["source"]})
        n += 1

    sum_io = round(sum(io["budget"] for io in brief["ios"]), 2)
    sum_lines = round(sum(li["budget"] for li in brief["line_items"]), 2)
    days_calc = (brief["flight_end"] - brief["flight_start"]).days + 1
    prior = priors["objectives"][brief["objective"]]
    shares = {c: float(prior[c]) for c in CHANNELS}
    amounts = mock.allocate(brief["total_budget"], shares)
    prog_existing = round(sum(li["budget"] for li in brief["line_items"] if li["channel"] == "programmatic"), 2)
    scale = round(amounts.get("programmatic", 0) / prog_existing, 4) if prog_existing else None
    analysed = [
        {"id": "A-01", "label": "Sum of insertion order budgets", "formula": "sum(IO budget)", "value": sum_io,
         "inputs": io_ids},
        {"id": "A-02", "label": "Reconciliation difference, total minus IO sum (must be 0)",
         "formula": "total budget - sum(IO budget)", "value": round(brief["total_budget"] - sum_io, 2),
         "inputs": ["O-01", "A-01"]},
        {"id": "A-03", "label": "Sum of line item budgets", "formula": "sum(line budget)", "value": sum_lines,
         "inputs": line_ids},
        {"id": "A-04", "label": "Flight length, inclusive of both ends", "formula": "(flight end - flight start) + 1",
         "value": days_calc, "inputs": ["O-03", "O-04"]},
        {"id": "A-05", "label": f"Objective prior shares for {brief['objective']} (assumption)",
         "formula": "priors.objectives[objective]",
         "value": " / ".join(f"{c} {shares[c]:g}%" for c in CHANNELS), "inputs": ["O-06"]},
        {"id": "A-06", "label": "Channel amounts from prior shares",
         "formula": "total budget x share / 100",
         "value": " / ".join(f"{c} {amounts[c]:,.2f}" for c in CHANNELS if c in amounts), "inputs": ["O-01", "A-05"]},
        {"id": "A-07", "label": "Programmatic scale factor for the brief's lines",
         "formula": "programmatic amount / sum of brief programmatic line budgets",
         "value": scale, "inputs": ["A-06", "A-03"]},
    ]
    return observed, analysed


def _brief_json(brief: dict) -> dict:
    return _json_safe(brief)


def _reference(brief: dict, observed: list[dict], analysed: list[dict], upload: dict, priors: dict,
               settings) -> dict:
    stage = brief["stage"] if brief["stage"] in STAGES_OK else None
    line_items = brief["line_items"]
    largest = max(line_items, key=lambda li: li["budget"])
    kpi = {"primary_kpi": largest["kpi_name"], "direction": largest["kpi_direction"],
           "target": largest["kpi_target"],
           "good_index_threshold": brief["good_index_threshold"] or settings.kpi_good_index}
    guardrails = [{"guardrail_id": f"G-{i + 1:02d}", "metric": g["metric"], "operator": g["operator"],
                   "threshold": g["threshold"], "applies_to": g["applies_to"], "source": "brief",
                   "status": "not_evaluated", "observed_value": None}
                  for i, g in enumerate(brief["guardrails"])]
    return {
        "campaign": {
            "advertiser": brief["advertiser"], "market": brief["market"], "currency": brief["currency"],
            "objective": brief["objective"], "campaign_name": brief["campaign_name"],
            "campaign_id": brief["campaign_id"], "flight_start": _iso(brief["flight_start"]),
            "flight_end": _iso(brief["flight_end"]), "flight_days": brief["flight_days"],
            "as_of_date": _iso(brief["as_of_date"]), "stage": stage,
        },
        "budget_basis": brief["budget_basis"] or "not stated in the brief",
        "kpi": kpi,
        "guardrails": guardrails,
        "layers": {"observed": {"source_files": [upload["filename"]], "items": observed},
                   "analysed": {"calculations": analysed}},
        "source_upload": {"upload_id": upload["upload_id"], "filename": upload["filename"],
                          "sha256": upload["sha256"], "dataset_id": brief["dataset_id"]},
    }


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


def checks(plan: dict, brief: dict) -> tuple[tuple[str, str] | None, list[str], bool]:
    """Budget, dates, identifiers. Returns (blocking (code, message) or None, warnings, grounding_ok)."""
    total = brief["total_budget"]
    warnings: list[str] = []
    blocking: tuple[str, str] | None = None
    brief_io = {io["io_id"]: io for io in brief["ios"]}
    brief_li = {li["line_item_id"]: li for li in brief["line_items"]}
    start, end = _iso(brief["flight_start"]), _iso(brief["flight_end"])  # strings when read back from storage
    grounding_ok = True

    allocated = round(sum(c["amount"] for c in plan["channel_split"]), 2)
    if allocated > total + TOLERANCE:
        blocking = ("BUDGET_EXCEEDED", f"allocated {allocated:,.2f} is above the budget {total:,.2f}")
    shares = sum(c["share_pct"] for c in plan["channel_split"])
    if abs(shares - 100) > 0.1:
        warnings.append(f"channel shares add to {shares:.2f}, not 100")
    if sum(1 for c in plan["channel_split"] if c["role"] == "lead") != 1:
        warnings.append("exactly one channel should have the lead role")
    if total - allocated > TOLERANCE:
        warnings.append(f"{total - allocated:,.2f} of the budget is not allocated")

    io_sum = round(sum(io["budget"] for io in plan["insertion_orders"]), 2)
    if io_sum > total + TOLERANCE:
        blocking = blocking or ("BUDGET_EXCEEDED", f"insertion orders add to {io_sum:,.2f}, above the budget")
    per_channel: dict[str, float] = {}
    for io in plan["insertion_orders"]:
        line_sum = round(sum(li["budget"] for li in io["line_items"]), 2)
        if abs(line_sum - io["budget"]) > TOLERANCE:
            warnings.append(f"IO {io['io_id']}: lines add to {line_sum:,.2f}, IO budget is {io['budget']:,.2f}")
        for li in io["line_items"]:
            per_channel[li["channel"]] = per_channel.get(li["channel"], 0) + li["budget"]
            if li["start_date"] < start or li["end_date"] > end:
                warnings.append(f"line {li['line_item_id']} runs outside the flight dates")
            if li["basis"] == "brief":
                if li["line_item_id"] not in brief_li:
                    grounding_ok = False
                    blocking = blocking or ("GROUNDING_FAILED", f"line {li['line_item_id']} is not in the brief")
            elif not li["line_item_id"].startswith("PROP-"):
                grounding_ok = False
                blocking = blocking or ("GROUNDING_FAILED", f"new line {li['line_item_id']} must use a PROP- id")
        if io["status"] == "proposed" and not io["io_id"].startswith("PROP-IO-"):
            grounding_ok = False
            blocking = blocking or ("GROUNDING_FAILED", f"new IO {io['io_id']} must use a PROP-IO- id")
        if io["status"] != "proposed" and io["io_id"] not in brief_io:
            grounding_ok = False
            blocking = blocking or ("GROUNDING_FAILED", f"IO {io['io_id']} is not in the brief")
    for entry in plan["channel_split"]:
        lines_total = round(per_channel.get(entry["channel"], 0), 2)
        if abs(lines_total - entry["amount"]) > TOLERANCE:
            warnings.append(f"{entry['channel']}: line budgets add to {lines_total:,.2f}, channel amount is "
                            f"{entry['amount']:,.2f}")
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


def _base_payload(ctx: RunContext, task: str) -> dict:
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


def run_pipeline(ctx: RunContext, case: dict) -> None:
    settings = ctx.settings
    ctx.start("extracting_text", "reading the brief workbook")
    upload = fetch_one(ctx.engine, "SELECT * FROM uploads WHERE upload_id = :u", {"u": ctx.upload_id})
    brief = parse_brief(ctx.read(upload["storage_uri"]))
    priors = json.loads((PROJECT_ROOT / settings.channel_mix_priors_file).read_text(encoding="utf-8"))
    observed, analysed = _observed_analysed(brief, priors, upload["filename"])
    ref = _reference(brief, observed, analysed, upload, priors, settings)
    ref["_total"] = brief["total_budget"]
    ctx.update_params({"brief": _brief_json(brief), "reference": _json_safe(ref), "priors": priors})
    ctx.done("extracting_text", f"{len(brief['ios'])} insertion orders, {len(brief['line_items'])} line items, "
                                f"{len(observed)} observed facts")

    system = _prompt("strategy_plan.md")
    payload = _base_payload(ctx, "strategy_plan")
    payload["output_schema_name"] = "plan.v1"
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    ctx.start("calling_llm", f"provider {settings.llm_provider}")
    try:
        result = call_llm(settings, system, user_text, mock.respond, "strategy_plan")
    except LLMFailed as exc:
        ctx.record_llm("strategy_plan", PROMPT_VERSION, system, user_text, failure=exc)
        raise
    ctx.record_llm("strategy_plan", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, {result.latency_ms} ms")

    ctx.start("parsing_llm_output", "checking JSON and the plan schema")
    provider = _provider_info(result)
    plan, errors = _parse_and_assemble(result.text, ref, provider, ctx.run_id)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected plan body as one JSON object only.")
        result2 = call_llm(settings, system, repair, mock.respond, "strategy_plan")
        ctx.record_llm("strategy_plan", PROMPT_VERSION, system, repair, result=result2, output_text=result2.text)
        result, provider = result2, _provider_info(result2)
        plan, errors = _parse_and_assemble(result2.text, ref, provider, ctx.run_id)
        if errors:
            ctx.failed("parsing_llm_output", "; ".join(errors[:3]))
            raise NeedsReview("LLM_INVALID_OUTPUT", "the model output did not match the plan contract after one repair")
    ctx.done("parsing_llm_output", "valid plan body")

    ctx.start("validating", "budget, flight dates, identifiers")
    blocking, warnings, grounding_ok = checks(plan, brief)
    validation = {"schema_valid": True, "budget_check": blocking is None or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": grounding_ok, "warnings": warnings}
    valid = blocking is None and grounding_ok
    version = ctx.save_version(plan, valid=valid, validation=validation)
    if not valid:
        ctx.failed("validating", blocking[1] if blocking else "grounding failed")
        raise NeedsReview(blocking[0] if blocking else "GROUNDING_FAILED", blocking[1] if blocking else "grounding failed")
    ctx.done("validating", f"{len(warnings)} warning(s)")
    ctx.start("saved", f"plan v{version}")
    ctx.done("saved", f"plan v{version} stored")
    ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model, fallback=result.fallback)
    ctx.audit("plan_generated", "run", ctx.run_id, {"version": version, "provider": result.provider,
                                                     "fallback": result.fallback})


def _chat_payload(ctx: RunContext, message: str, history: list[dict], current: dict) -> dict:
    payload = _base_payload(ctx, "strategy_chat")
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


def run_chat(ctx: RunContext, case: dict, message: str, history: list[dict], current: dict) -> dict:
    settings = ctx.settings
    system = _prompt("strategy_chat.md")
    user_text = json.dumps(_chat_payload(ctx, message, history, current), default=str, ensure_ascii=False)
    try:
        result = call_llm(settings, system, user_text, mock.respond, "strategy_chat")
    except LLMFailed as exc:
        ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, failure=exc)
        raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
    ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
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

    ref = ctx.params["reference"]
    ref["_total"] = ctx.params["brief"]["total_budget"]
    plan, errors = _parse_and_assemble(json.dumps(answer["plan"]), ref, _provider_info(result), ctx.run_id)
    if plan is None:
        return {"reply": answer["reply"] + " (The new plan failed validation; the previous version stays current.)",
                "layers": layers, "regenerated": False, "plan_version": current_version,
                "warnings": errors[:3]}
    plan["plan_meta"]["provider"] = {"name": result.provider, "model": result.model, "fallback": result.fallback,
                                     "prompt_version": PROMPT_VERSION}
    blocking, warnings, grounding_ok = checks(plan, ctx.params["brief"])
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
