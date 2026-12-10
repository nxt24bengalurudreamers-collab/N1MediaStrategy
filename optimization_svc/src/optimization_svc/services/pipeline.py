"""Optimization pipeline: one campaign folder in, a validated plan version out (doc/data/optimization_campaign_folder_v1.md).

Stages run in order and report through RunContext (start, done, failed). The folder holds the media brief and flat
CSV files. Every CSV becomes a DataFrame with its own dataframe_id. The daily line-item file drives pacing, quadrant
and the next-window envelope (unchanged). The KPI engine computes every metric the files support, then the model
proposes the insertion orders and line items, inside the envelope and the remaining budget. Code assembles the plan,
checks it and saves the version. Every object used is linked in trace_links (decision D-054).

A repair retry runs once when the model output is not valid JSON or breaks the plan schema. A blocking check failure
saves the version as invalid and raises NeedsReview. Every stage and LLM call is recorded by RunContext.
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import text

from platform_svc.common.db import execute, fetch_one
from platform_svc.common.helpers import ApiError, new_id, now_iso
from platform_svc.common.settings import Settings
from platform_svc.llm import LLMFailed, call_llm
from platform_svc.services.plan_runs import NeedsReview, RunContext
from platform_svc.services.trace import add_link

from ..analytics.analysis import analyse
from ..analytics.kpi_engine import ALL, build_table, file_role, load_catalogue, objective_key
from ..analytics.pivots import pivot_channel, pivot_day, pivot_line_item, to_csv
from ..ingest.campaign_folder import frame_csv, load_frames, read_brief
from ..ingest.daily_file import parse_daily
from ..models.constants import PIVOT_SUMMARY_DAYS, PROMPT_VERSION
from .assembly import assembly_reference, build_reference, parse_and_assemble, provider_info
from .chat import known_line_ids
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


def persist_files(ctx: RunContext, input_row: dict, frames: dict, roles: dict[str, str]) -> dict[str, str]:
    """One optimization_input_files row per CSV, and the frame content as CSV in the run's output folder.
    Returns {file name: dataframe_id}."""
    ids: dict[str, str] = {}
    for name, item in frames.items():
        frame = item["df"]
        df_id = new_id("dfr")
        uri = ctx.write_output(f"input_frames/{df_id}.csv", frame_csv(frame))
        columns = [str(c) for c in frame.columns]
        execute(ctx.engine,
                "INSERT INTO optimization_input_files (dataframe_id, input_id, run_id, environment_id, file_name, "
                "file_role, file_sha256, size_bytes, row_count, column_count, footer_rows_skipped, columns_json, "
                "frame_uri, created_at) VALUES (:id, :inp, :r, :e, :fn, :role, :sha, :sz, :rc, :cc, :fr, :cj, :uri, :t)",
                {"id": df_id, "inp": input_row["input_id"], "r": ctx.run_id, "e": ctx.env, "fn": name,
                 "role": roles[name], "sha": item["sha256"], "sz": item["size_bytes"], "rc": len(frame),
                 "cc": len(columns), "fr": item["footer_rows_skipped"], "cj": json.dumps(columns), "uri": uri,
                 "t": now_iso()})
        add_link(ctx.engine, ctx.run_id, ctx.env, "optimization_input", input_row["input_id"], "contains_file",
                 "dataframe", df_id, ctx.actor_id)
        ids[name] = df_id
    return ids


def persist_kpi_table(ctx: RunContext, input_id: str, table_id: str, objective: str | None, table: dict,
                      file_ids: dict[str, str], view_uri: str) -> None:
    """The KPI table: one header row, the metric availability list and every KPI row (in one transaction)."""
    rows, availability = table["rows"], table["availability"]
    computed = {r["metric_key"] for r in rows if r["dimension_key"] == ALL}
    execute(ctx.engine,
            "INSERT INTO optimization_kpi_tables (kpi_table_id, run_id, input_id, environment_id, objective, "
            "metric_count, row_count, view_uri, created_at) VALUES (:id, :r, :inp, :e, :obj, :mc, :rc, :uri, :t)",
            {"id": table_id, "r": ctx.run_id, "inp": input_id, "e": ctx.env, "obj": objective,
             "mc": len(computed), "rc": len(rows), "uri": view_uri, "t": now_iso()})
    with ctx.engine.begin() as conn:
        if availability:
            conn.execute(text(
                "INSERT INTO optimization_metric_availability (availability_id, kpi_table_id, run_id, metric_key, "
                "dataframe_id, status, missing_fields_json, suggested_for_objective) "
                "VALUES (:id, :t, :r, :m, :df, :s, :mf, :sg)"),
                [{"id": new_id("avl"), "t": table_id, "r": ctx.run_id, "m": a["metric_key"],
                  "df": file_ids.get(a["file_name"]), "s": a["status"], "mf": json.dumps(a["missing_fields"]),
                  "sg": bool(a["suggested_for_objective"])} for a in availability])
        if rows:
            conn.execute(text(
                "INSERT INTO optimization_kpi_rows (kpi_row_id, kpi_table_id, run_id, metric_key, dataframe_id, "
                "dimension_key, dimension_value, numerator, denominator, metric_value, row_count, is_default_all, "
                "in_llm_view) VALUES (:id, :t, :r, :m, :df, :dk, :dv, :n, :d, :mv, :rc, :da, :iv)"),
                [{"id": row["kpi_row_id"], "t": table_id, "r": ctx.run_id, "m": row["metric_key"],
                  "df": file_ids.get(row["file_name"]), "dk": row["dimension_key"],
                  "dv": row["dimension_value"], "n": row["numerator"], "d": row["denominator"],
                  "mv": row["metric_value"], "rc": row["row_count"], "da": bool(row["is_default_all"]),
                  "iv": bool(row["in_llm_view"])} for row in rows])
    for file_name in sorted({r["file_name"] for r in rows}):
        if file_name in file_ids:
            add_link(ctx.engine, ctx.run_id, ctx.env, "kpi_table", table_id, "derived_from", "dataframe",
                     file_ids[file_name], ctx.actor_id)


def kpi_calculations(table_rows: list[dict], cat: dict) -> list[dict]:
    """The best campaign total per metric, as analysed calculations (layers.analysed) with the KPI row as input."""
    metrics = {m["key"]: m for m in cat["metrics"]}
    out = []
    for row in table_rows:
        if not row["in_llm_view"] or row["dimension_key"] != ALL or row["metric_value"] is None:
            continue
        metric = metrics[row["metric_key"]]
        out.append({"id": f"K-{len(out) + 1:02d}", "label": f"{metric['label']} ({row['file_name']})",
                    "formula": metric["formula"], "value": round(row["metric_value"], 4),
                    "inputs": [row["kpi_row_id"]]})
    return out


def run_pipeline(ctx: RunContext, case: dict) -> None:
    settings = ctx.settings
    cat = load_catalogue()
    upload = fetch_one(ctx.engine, "SELECT * FROM uploads WHERE upload_id = :u", {"u": ctx.upload_id})
    input_row = fetch_one(ctx.engine, "SELECT * FROM optimization_inputs WHERE upload_id = :u", {"u": ctx.upload_id})
    if input_row is None:
        raise ApiError(422, "VALIDATION_FAILED", "the campaign folder was not selected through the folder API")

    # ---- extracting data: brief facts and every CSV as a DataFrame --------------------------------------
    ctx.start("extracting_data", "campaign folder: brief and CSV files")
    folder = Path(upload["storage_uri"])
    brief, _brief_bytes, brief_name = read_brief(folder)
    excluded = json.loads(input_row["excluded_files_json"] or "[]")
    frames = load_frames(folder, tuple(excluded))
    roles = {name: file_role(list(item["df"].columns), cat) for name, item in frames.items()}
    daily_name = next((name for name in frames if roles[name] == "daily_line_item"), None)
    if daily_name is None:
        raise ApiError(422, "DATA_INVALID", "the folder has no daily line-item file (Date, Partner, Line Item ID, "
                                            "Total Conversions)")
    daily = parse_daily(frames[daily_name]["bytes"])
    file_ids = persist_files(ctx, input_row, frames, roles)
    add_link(ctx.engine, ctx.run_id, ctx.env, "upload", ctx.upload_id, "selected_input", "optimization_input",
             input_row["input_id"], ctx.actor_id)
    ctx.done("extracting_data", f"{len(frames)} files as data frames ({len(excluded)} excluded for PII); brief {brief_name}; daily file {daily_name} "
                                f"({len(daily['rows'])} rows, {daily['footer_rows_skipped']} footer rows skipped)")

    # ---- building pivots (daily line-item file) -------------------------------------------------------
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

    # ---- analysing (pacing, quadrant, envelope on the daily file) ---------------------------------------
    ctx.start("analysing", "pacing, KPI index, quadrant, envelope (daily file)")
    analysis = analyse(rows, brief, ctx.params["window_days"], ctx.params["horizon_days"], settings,
                       daily_name, daily["footer_rows_skipped"])
    ctx.update_params({"analysis": json_safe(analysis)})
    ctx.done("analysing", f"quadrants {analysis['counts']}; campaign remaining "
                          f"{analysis['campaign_remaining']:,.2f} {brief['currency']}")
    store_run_summary(ctx, analysis)

    # ---- building the KPI table (brute force over every file) ------------------------------------------
    ctx.start("building_kpis", "every metric the files support, by total and by group")
    objective = objective_key(brief["objective"], cat)
    table_id = new_id("kpt")
    table = build_table(table_id, {name: {"df": item["df"]} for name, item in frames.items()}, cat, objective)
    view_uri = ctx.write_output("kpi_view.json", json.dumps(table["view"], ensure_ascii=False).encode("utf-8"))
    persist_kpi_table(ctx, input_row["input_id"], table_id, objective, table, file_ids, view_uri)
    calculations = kpi_calculations(table["rows"], cat)
    reference = build_reference(brief, upload, case, [brief_name] + sorted(frames), settings, calculations)
    ctx.update_params({"reference": json_safe(reference), "kpi_view": json_safe(table["view"]),
                       "kpi": {"kpi_table_id": table_id, "objective": objective,
                               "row_count": len(table["rows"]),
                               "computed_metrics": sorted({r["metric_key"] for r in table["rows"]
                                                          if r["dimension_key"] == ALL})}})
    ctx.done("building_kpis", f"{len(table['rows'])} KPI rows; objective {objective or 'not recognised'}; "
                              f"{len(calculations)} totals in the view")

    # ---- calling the model -----------------------------------------------------------------------------
    system = read_prompt("optimization_plan.md")
    payload = build_payload("optimization_plan", ctx.params, settings)
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    ctx.start("calling_llm", f"provider {settings.llm_provider}")
    try:
        result = call_llm(settings, system, user_text, mock_respond, "optimization_plan")
    except LLMFailed as exc:
        ctx.record_llm("optimization_plan", PROMPT_VERSION, system, user_text, failure=exc)
        raise
    call_id = ctx.record_llm("optimization_plan", PROMPT_VERSION, system, user_text, result=result,
                             output_text=result.text)
    add_link(ctx.engine, ctx.run_id, ctx.env, "kpi_table", table_id, "input_to_llm", "llm_call", call_id, ctx.actor_id)
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, {result.latency_ms} ms")

    # ---- parsing ----------------------------------------------------------------------------------------
    ctx.start("parsing_llm_output", "checking JSON and the plan schema")
    provider = provider_info(result)
    plan, errors = parse_and_assemble(result.text, assembly_reference(ctx.params), provider, ctx.run_id)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected plan body as one JSON object only.")
        result2 = call_llm(settings, system, repair, mock_respond, "optimization_plan")
        call_id = ctx.record_llm("optimization_plan", PROMPT_VERSION, system, repair, result=result2,
                                 output_text=result2.text)
        add_link(ctx.engine, ctx.run_id, ctx.env, "kpi_table", table_id, "input_to_llm", "llm_call", call_id,
                 ctx.actor_id)
        result, provider = result2, provider_info(result2)
        plan, errors = parse_and_assemble(result2.text, assembly_reference(ctx.params), provider, ctx.run_id)
        if errors:
            ctx.failed("parsing_llm_output", "; ".join(errors[:3]))
            raise NeedsReview("LLM_INVALID_OUTPUT", "the model output did not match the plan contract after one repair")
    ctx.done("parsing_llm_output", f"{len(plan['insertion_orders'] or [])} insertion orders, "
                                   f"{len(plan['actions'])} actions")

    # ---- validating and saving --------------------------------------------------------------------------
    ctx.start("validating", "step size, tracking first, budget, grounding, insertion-order totals")
    blocking, warnings, grounding_ok = checks(plan, ctx.params["analysis"], settings, known_line_ids(ctx.params))
    validation = {"schema_valid": True, "budget_check": blocking is None or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": grounding_ok, "warnings": warnings}
    valid = blocking is None and grounding_ok
    version = ctx.save_version(plan, valid=valid, validation=validation)
    version_row = ctx.version_row(version)
    if version_row:
        add_link(ctx.engine, ctx.run_id, ctx.env, "plan_version", version_row["plan_version_id"], "produced_by",
                 "llm_call", call_id, ctx.actor_id)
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
