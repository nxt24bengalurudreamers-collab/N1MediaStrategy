"""Optimization pipeline: one daily DV360 file in, a validated plan version out (doc/architecture/12 section 7.2).

Stages run in order and report through RunContext (start, done, failed). Pivot tables are written as CSV outputs.
Code computes pacing, KPI index, quadrant and the next-window envelope. The model proposes actions inside the
envelope and writes the reasoning. Code assembles the plan, validates it and saves the version. The reference brief
(budgets, KPI targets, guardrails) comes from the demo use case config (assumption A-OPT-01).

A repair retry runs once when the model output is not valid JSON or breaks the plan schema. A blocking check failure
saves the version as invalid and raises NeedsReview. Every stage and LLM call is recorded by RunContext.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import now_iso
from platform_svc.common.db import execute, fetch_one
from platform_svc.llm import LLMFailed, call_llm
from platform_svc.services.plan_runs import NeedsReview, RunContext
from platform_svc.common.settings import Settings

from ..analytics.analysis import analyse
from ..analytics.pivots import pivot_channel, pivot_day, pivot_line_item, to_csv
from ..ingest.daily_file import parse_daily
from ..ingest.reference import load_reference_brief, reference_file
from ..models.constants import PIVOT_SUMMARY_DAYS, PROMPT_VERSION
from .assembly import assembly_reference, build_reference, parse_and_assemble, provider_info
from .checks import checks
from .mock_responder import respond as mock_respond
from .payload import build_payload, read_prompt


def prepare_params(settings: Settings, body) -> dict:
    """Window and horizon in days: the request value, or the environment default.

    The defaults come from DEFAULT_WINDOW_DAYS and DEFAULT_HORIZON_DAYS.
    """
    return {"window_days": body.window_days or settings.default_window_days,
            "horizon_days": body.horizon_days or settings.default_horizon_days}


def json_safe(value):
    return json.loads(json.dumps(value, default=str))


def store_run_summary(ctx: RunContext, analysis: dict) -> None:
    """Insert the one summary row for this run (table optimization_run_summary, migration 0001_optimization_v1).

    horizon_days is the effective horizon, after the cap at the flight end. tracking_break_count counts lines whose
    CPA tracking is broken in the window.
    """
    window = analysis["window"]
    execute(ctx.engine,
            "INSERT INTO optimization_run_summary (run_id, environment_id, analysis_start, analysis_end, "
            "analysis_days, horizon_days, line_item_count, quadrant_counts_json, campaign_remaining, "
            "tracking_break_count, created_at) "
            "VALUES (:r, :e, :s, :en, :ad, :hd, :li, :qc, :cr, :tb, :t)",
            {"r": ctx.run_id, "e": ctx.env, "s": window["analysis_start"], "en": window["analysis_end"],
             "ad": window["analysis_days"], "hd": window["horizon_days"], "li": len(analysis["diagnosis"]),
             "qc": json.dumps(analysis["counts"]), "cr": analysis["campaign_remaining"],
             "tb": sum(1 for d in analysis["diagnosis"] if d["tracking_break"]), "t": now_iso()})


def run_pipeline(ctx: RunContext, case: dict) -> None:
    settings = ctx.settings
    ctx.start("extracting_data", "reading the daily file")
    upload = fetch_one(ctx.engine, "SELECT * FROM uploads WHERE upload_id = :u", {"u": ctx.upload_id})
    daily = parse_daily(ctx.read(upload["storage_uri"]))
    brief = load_reference_brief(case)
    reference_name = reference_file(case).name
    ctx.done("extracting_data", f"{len(daily['rows'])} data rows, {daily['footer_rows_skipped']} footer rows skipped; "
                                f"reference brief {reference_name}")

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
        "day": pivots["pivot_day"][-PIVOT_SUMMARY_DAYS:]}})
    ctx.done("building_pivots", f"{len(pivots['pivot_line_item'])} line items, {len(pivots['pivot_day'])} days, "
                                f"{len(pivots['pivot_channel'])} channel types")

    ctx.start("analysing", "pacing, KPI index, quadrant, envelope")
    analysis = analyse(rows, brief, ctx.params["window_days"], ctx.params["horizon_days"], settings,
                       upload["filename"], daily["footer_rows_skipped"])
    reference = build_reference(brief, upload, case, reference_name, settings)
    ctx.update_params({"reference": json_safe(reference), "analysis": json_safe(analysis)})
    ctx.done("analysing", f"quadrants {analysis['counts']}; campaign remaining "
                          f"{analysis['campaign_remaining']:,.2f} {brief['currency']}")
    store_run_summary(ctx, analysis)

    system = read_prompt("optimization_plan.md")
    payload = build_payload("optimization_plan", ctx.params, settings)
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    ctx.start("calling_llm", f"provider {settings.llm_provider}")
    try:
        result = call_llm(settings, system, user_text, mock_respond, "optimization_plan")
    except LLMFailed as exc:
        ctx.record_llm("optimization_plan", PROMPT_VERSION, system, user_text, failure=exc)
        raise
    ctx.record_llm("optimization_plan", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, {result.latency_ms} ms")

    ctx.start("parsing_llm_output", "checking JSON and the plan schema")
    provider = provider_info(result)
    plan, errors = parse_and_assemble(result.text, assembly_reference(ctx.params), provider, ctx.run_id)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected plan body as one JSON object only.")
        result2 = call_llm(settings, system, repair, mock_respond, "optimization_plan")
        ctx.record_llm("optimization_plan", PROMPT_VERSION, system, repair, result=result2, output_text=result2.text)
        result, provider = result2, provider_info(result2)
        plan, errors = parse_and_assemble(result2.text, assembly_reference(ctx.params), provider, ctx.run_id)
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
