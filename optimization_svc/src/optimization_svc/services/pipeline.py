"""Optimization v1 pipeline: campaign folder in, a validated optimization proposal out
(doc/data/optimization_v1_pipeline.md; flow doc/flowDetails/optimization_v1_flow.md).

Stages: extracting_data -> building_pivots -> analysing -> loading_context -> calling_llm -> parsing_llm_output ->
validating -> saved. Inputs: the media brief (IO summary, insertion orders, line items, guardrails), the SDF
insertion-order and line-item files, and one CSV per dimension (creative, device, geography). Each dimension gets
its own pivot table (no cross-dimension merge). Code computes pacing and KPIs to date; the model writes the analysis
narrative, the verdict, 5 to 10 lines of reasoning backed by the playbook and the historical memory, and the new
remaining budget per line item. Code rescales, totals and checks it and saves a plan version.

Every object used is linked in trace_links (input files, pivots, memory rows, playbook, LLM calls, plan version).
One repair retry runs when the model output misses required parts.
"""
from __future__ import annotations

import json
from pathlib import Path

from platform_svc.common.db import execute, fetch_one
from platform_svc.common.helpers import ApiError, new_id, now_iso
from platform_svc.llm import LLMFailed, call_llm
from platform_svc.services.playbook import read_playbook
from platform_svc.services.plan_runs import NeedsReview, RunContext
from platform_svc.services.trace import add_link

from ..analytics.kpis import load_kpi_defs
from ..analytics.pacing import analyse_to_date
from ..analytics.pivots import daily_pivot, dimension_highlights, dimension_pivot, line_item_pivot, to_csv
from ..config import optimization_config, resolve
from ..ingest.campaign_folder import (SDF_IO_FIELDS, SDF_LI_FIELDS, find_file, frame_csv, read_brief,
                                      read_csv_table, sha256_of, sdf_settings)
from . import mock_responder
from .memory import ensure_seeded, fetch_similar
from .payload import build_payload, read_prompt
from .proposal import PROMPT_VERSION, assemble, checks, parse_body, strict_context


def prepare_params(settings, body) -> dict:
    return {}


def json_safe(value):
    return json.loads(json.dumps(value, default=str))


def provider_info(result) -> dict:
    return {"name": result.provider, "model": result.model, "fallback": bool(result.fallback)}


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def campaign_facts(brief: dict) -> dict:
    return {"advertiser": brief["advertiser"], "brand": brief.get("brand") or brief["advertiser"],
            "vertical": brief.get("vertical"), "subdomain": brief.get("subdomain"), "market": brief["market"],
            "currency": brief["currency"], "objective": brief["objective"], "campaign_name": brief["campaign_name"],
            "campaign_id": brief["campaign_id"], "flight_start": _iso(brief["flight_start"]),
            "flight_end": _iso(brief["flight_end"]), "flight_days": brief["flight_days"],
            "dataset_id": brief.get("dataset_id")}


def persist_file(ctx: RunContext, input_id: str, name: str, role: str, data: bytes, frame, skipped: int) -> str:
    """One optimization_input_files row and the frame as CSV in the run output folder. Returns the dataframe_id."""
    df_id = new_id("dfr")
    uri = ctx.write_output(f"input_frames/{df_id}.csv", frame_csv(frame))
    columns = [str(c) for c in frame.columns]
    execute(ctx.engine,
            "INSERT INTO optimization_input_files (dataframe_id, input_id, run_id, environment_id, file_name, "
            "file_role, file_sha256, size_bytes, row_count, column_count, footer_rows_skipped, columns_json, "
            "frame_uri, created_at) VALUES (:id, :inp, :r, :e, :fn, :role, :sha, :sz, :rc, :cc, :fr, :cj, :uri, :t)",
            {"id": df_id, "inp": input_id, "r": ctx.run_id, "e": ctx.env, "fn": name, "role": role,
             "sha": sha256_of(data), "sz": len(data), "rc": len(frame), "cc": len(columns), "fr": skipped,
             "cj": json.dumps(columns), "uri": uri, "t": now_iso()})
    add_link(ctx.engine, ctx.run_id, ctx.env, "optimization_input", input_id, "contains_file", "dataframe", df_id,
             ctx.actor_id)
    return df_id


def persist_pivots(ctx: RunContext, input_id: str, objective: str, pivots: dict, file_ids: dict, view_uri: str) -> str:
    """The pivot KPIs as one optimization_kpi_tables row and one optimization_kpi_rows row per value and KPI."""
    table_id = new_id("kpt")
    rows = []
    for dim, pivot in pivots.items():
        df_id = file_ids.get(pivot["file_name"])
        for key in pivot["kpis"]:
            rows.append({"m": key, "df": df_id, "dk": dim, "dv": "ALL", "mv": pivot["total"].get(key), "rc": 0,
                         "da": True})
            for r in pivot["rows"]:
                rows.append({"m": key, "df": df_id, "dk": dim, "dv": r["value"], "mv": r.get(key),
                             "rc": r["row_count"], "da": False})
    execute(ctx.engine,
            "INSERT INTO optimization_kpi_tables (kpi_table_id, run_id, input_id, environment_id, objective, "
            "metric_count, row_count, view_uri, created_at) VALUES (:id, :r, :inp, :e, :obj, :mc, :rc, :uri, :t)",
            {"id": table_id, "r": ctx.run_id, "inp": input_id, "e": ctx.env, "obj": objective,
             "mc": len({r["m"] for r in rows}), "rc": len(rows), "uri": view_uri, "t": now_iso()})
    from sqlalchemy import text
    with ctx.engine.begin() as conn:
        if rows:
            conn.execute(text(
                "INSERT INTO optimization_kpi_rows (kpi_row_id, kpi_table_id, run_id, metric_key, dataframe_id, "
                "dimension_key, dimension_value, numerator, denominator, metric_value, row_count, is_default_all, "
                "in_llm_view) VALUES (:id, :t, :r, :m, :df, :dk, :dv, NULL, NULL, :mv, :rc, :da, :iv)"),
                [{**row, "id": new_id("kpr"), "t": table_id, "r": ctx.run_id, "iv": True} for row in rows])
    for pivot in pivots.values():
        if pivot["file_name"] in file_ids:
            add_link(ctx.engine, ctx.run_id, ctx.env, "kpi_table", table_id, "derived_from", "dataframe",
                     file_ids[pivot["file_name"]], ctx.actor_id)
    return table_id


def store_analysis(ctx: RunContext, input_id: str, brief: dict, analysis: dict, uri: str) -> None:
    c, a = analysis["campaign"], analysis["as_of"]
    execute(ctx.engine, "DELETE FROM optimization_analysis WHERE run_id = :r", {"r": ctx.run_id})
    execute(ctx.engine,
            "INSERT INTO optimization_analysis (run_id, environment_id, input_id, campaign_id, data_start, data_end, "
            "flight_days, days_elapsed, days_remaining, total_budget, spend_to_date, expected_spend_to_date, "
            "pacing_pct, remaining_budget, code_signal, line_item_count, guardrail_failures, analysis_uri, created_at) "
            "VALUES (:r, :e, :i, :c, :ds, :de, :fd, :el, :rd, :tb, :sp, :ex, :pp, :rb, :cs, :lc, :gf, :uri, :t)",
            {"r": ctx.run_id, "e": ctx.env, "i": input_id, "c": brief.get("campaign_id"), "ds": a["data_start"],
             "de": a["data_end"], "fd": a["flight_days"], "el": a["days_elapsed"], "rd": a["days_remaining"],
             "tb": c["budget"], "sp": c["spend_to_date"], "ex": c["expected_spend_to_date"], "pp": c["pacing_pct"],
             "rb": c["remaining_budget"], "cs": analysis["code_signal"], "lc": len(analysis["line_items"]),
             "gf": sum(1 for g in analysis["guardrails"] if g["status"] == "fail"), "uri": uri, "t": now_iso()})


def call_and_parse(ctx: RunContext, system: str, user_text: str, purpose: str, known: set[str], cfg,
                   remaining: float, analysis: dict):
    """One model call plus one repair retry. The first answer is checked strictly (every line item, amounts add to
    the remaining budget); the repaired answer leniently (code rescales with a warning). Returns (body, result,
    call_ids) or raises NeedsReview."""
    call_ids = []
    try:
        result = call_llm(ctx.settings, system, user_text, mock_responder.respond, purpose)
    except LLMFailed as exc:
        ctx.record_llm(purpose, PROMPT_VERSION, system, user_text, failure=exc)
        raise
    call_ids.append(ctx.record_llm(purpose, PROMPT_VERSION, system, user_text, result=result, output_text=result.text))
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, {result.latency_ms} ms")
    ctx.start("parsing_llm_output", "JSON, verdict, reasoning lines, a budget for every line item")
    baseline, failing = strict_context(analysis)
    body, errors = parse_body(result.text, known, cfg, remaining, baseline, failing)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected answer as one JSON object with every required key.")
        result = call_llm(ctx.settings, system, repair, mock_responder.respond, purpose)
        call_ids.append(ctx.record_llm(purpose, PROMPT_VERSION, system, repair, result=result,
                                       output_text=result.text))
        body, errors = parse_body(result.text, known, cfg)
        if errors:
            ctx.failed("parsing_llm_output", "; ".join(errors[:3]))
            raise NeedsReview("LLM_INVALID_OUTPUT", "the model output missed required parts after one repair: "
                              + "; ".join(errors[:3]))
    return body, result, call_ids


def save_plan(ctx: RunContext, plan: dict, warnings: list[str], call_ids: list[str], change_request: str | None = None,
              parent_version: int | None = None) -> tuple[int, tuple[str, str] | None, list[str]]:
    blocking, check_warnings = checks(plan)
    warnings = list(dict.fromkeys(warnings + check_warnings))
    validation = {"schema_valid": True, "budget_check": blocking is None, "grounding_check": True,
                  "warnings": warnings}
    version = ctx.save_version(plan, valid=blocking is None, validation=validation, change_request=change_request,
                               parent_version=parent_version)
    row = ctx.version_row(version)
    if row:
        for call_id in call_ids:
            add_link(ctx.engine, ctx.run_id, ctx.env, "plan_version", row["plan_version_id"], "produced_by",
                     "llm_call", call_id, ctx.actor_id)
        for memory_id in plan["reasoning"]["memory_refs"]:
            add_link(ctx.engine, ctx.run_id, ctx.env, "plan_version", row["plan_version_id"], "cites_memory",
                     "optimization_memory", memory_id, ctx.actor_id)
    return version, blocking, warnings


def run_pipeline(ctx: RunContext, case: dict) -> None:
    settings, cfg = ctx.settings, optimization_config()
    defs = load_kpi_defs(cfg.pivot_kpis_file)
    upload = fetch_one(ctx.engine, "SELECT * FROM uploads WHERE upload_id = :u", {"u": ctx.upload_id})
    input_row = fetch_one(ctx.engine, "SELECT * FROM optimization_inputs WHERE upload_id = :u", {"u": ctx.upload_id})
    if input_row is None:
        raise ApiError(422, "VALIDATION_FAILED", "the campaign folder was not selected through the folder API")
    input_id = input_row["input_id"]
    add_link(ctx.engine, ctx.run_id, ctx.env, "upload", ctx.upload_id, "selected_input", "optimization_input",
             input_id, ctx.actor_id)

    # ---- extracting data ------------------------------------------------------------------------------
    ctx.start("extracting_data", "media brief, SDF insertion orders and line items, dimension files")
    folder = Path(upload["storage_uri"])
    excluded = set(json.loads(input_row["excluded_files_json"] or "[]"))
    brief, brief_bytes, brief_name = read_brief(folder)
    file_ids: dict[str, str] = {}
    source_files = [{"file": brief_name, "role": "media_brief", "sha256": sha256_of(brief_bytes)}]
    sdf = {}
    for role, pattern, id_col, fields in (("sdf_insertion_orders", cfg.sdf_io_pattern, "Io Id", SDF_IO_FIELDS),
                                          ("sdf_line_items", cfg.sdf_li_pattern, "Line Item Id", SDF_LI_FIELDS)):
        path = find_file(folder, pattern)
        if path is None or path.name in excluded:
            sdf[role] = {}
            continue
        data = path.read_bytes()
        frame, skipped = read_csv_table(data, path.name)
        file_ids[path.name] = persist_file(ctx, input_id, path.name, role, data, frame, skipped)
        source_files.append({"file": path.name, "role": role, "sha256": sha256_of(data), "rows": len(frame),
                             "dataframe_id": file_ids[path.name]})
        sdf[role] = sdf_settings(frame, id_col, fields)
    frames = {}
    for dim, pattern in cfg.dimension_files.items():
        path = find_file(folder, pattern)
        if path is None or path.name in excluded:
            continue
        data = path.read_bytes()
        frame, skipped = read_csv_table(data, path.name)
        file_ids[path.name] = persist_file(ctx, input_id, path.name, dim, data, frame, skipped)
        frames[dim] = (path.name, frame)
        dates = sorted(frame["Date"].astype(str)) if "Date" in frame.columns and len(frame) else []
        source_files.append({"file": path.name, "role": dim, "sha256": sha256_of(data), "rows": len(frame),
                             "footer_rows_skipped": skipped, "dataframe_id": file_ids[path.name],
                             "date_range": [dates[0], dates[-1]] if dates else None})
    if cfg.line_item_source not in frames:
        raise ApiError(422, "DATA_INVALID", f"the folder has no {cfg.line_item_source} file "
                                            f"({cfg.dimension_files.get(cfg.line_item_source)}); it carries line item "
                                            f"delivery for pacing")
    ctx.done("extracting_data", f"brief {brief_name} ({len(brief['ios'])} insertion orders, "
                                f"{len(brief['line_items'])} line items); SDF {len(sdf['sdf_line_items'])} line items; "
                                f"dimension files: {', '.join(f'{d} ({len(f[1])} rows)' for d, f in frames.items())}")

    # ---- pivots ----------------------------------------------------------------------------------------
    ctx.start("building_pivots", "one pivot per dimension; no cross-dimension merge")
    dim_cols = {d: [c.strip() for c in cols.split("|")] for d, cols in cfg.dimension_columns.items()}
    pivots = {d: dimension_pivot(d, name, frame, dim_cols.get(d, []), defs) for d, (name, frame) in frames.items()}
    src_name, src_frame = frames[cfg.line_item_source]
    li_pivot = line_item_pivot(src_frame, defs)
    daily = daily_pivot(src_frame, defs)
    daily_li = daily_pivot(src_frame, defs, by_line_item=True)
    highlights = dimension_highlights(pivots)
    pivot_meta = []
    for name, records in [(f"pivot_{d}", p["rows"]) for d, p in pivots.items()] + \
                         [("pivot_line_item", li_pivot), ("pivot_day", daily)]:
        uri = ctx.write_output(f"pivots/{name}.csv", to_csv(records))
        pivot_meta.append({"name": name, "file_name": f"{name}.csv", "row_count": len(records), "storage_uri": uri})
    view_uri = ctx.write_output("pivots/pivots.json", json.dumps(json_safe(pivots), ensure_ascii=False).encode())
    table_id = persist_pivots(ctx, input_id, brief["objective"], pivots, file_ids, view_uri)
    ctx.update_params({"pivots": pivot_meta, "kpi_table_id": table_id})
    ctx.done("building_pivots", "; ".join(f"{d}: {len(p['rows'])} values, {len(p['kpis'])} KPIs"
                                          for d, p in pivots.items()) + f"; {len(li_pivot)} line items, {len(daily)} days")

    # ---- analysis to date -------------------------------------------------------------------------------
    ctx.start("analysing", "pacing, KPI index against target, guardrails, what works")
    analysis = json_safe(analyse_to_date(brief, li_pivot, daily, daily_li, sdf["sdf_line_items"], defs, cfg, settings))
    analysis_uri = ctx.write_output("analysis_to_date.json", json.dumps(analysis, ensure_ascii=False).encode())
    store_analysis(ctx, input_id, brief, analysis, analysis_uri)
    c = analysis["campaign"]
    ctx.done("analysing", f"day {analysis['as_of']['days_elapsed']} of {analysis['as_of']['flight_days']}; spent "
                          f"{c['spend_to_date']:,.2f} of {c['budget']:,.2f} {brief['currency']} (pacing "
                          f"{c['pacing_pct']}%); code signal {analysis['code_signal']}")

    # ---- playbook and memory ----------------------------------------------------------------------------
    ctx.start("loading_context", "playbook and historical optimization memory (same domain)")
    pb_path = resolve(cfg.playbook_file)
    if not pb_path.exists():
        raise ApiError(500, "PLAYBOOK_MISSING", "the playbook set in OPTIMIZATION_PLAYBOOK_FILE was not found")
    playbook = read_playbook(pb_path)
    ensure_seeded(ctx.engine, cfg)
    brief_text = " ".join(str(v) for v in (brief["advertiser"], brief.get("vertical"), brief.get("subdomain"),
                                           brief["campaign_name"], brief["objective"]) if v)
    memory = json_safe(fetch_similar(ctx.engine, brief, brief_text, analysis["as_of"]["days_elapsed"],
                                     cfg.memory_max_rows, brief.get("vertical"), brief.get("subdomain"), ctx.env))
    for row in memory["rows"]:
        add_link(ctx.engine, ctx.run_id, ctx.env, "run", ctx.run_id, "used_memory", "optimization_memory",
                 row["memory_id"], ctx.actor_id)
    playbook_meta = {"file": playbook["file"], "slides": playbook["slides"], "chars": playbook["chars"],
                     "chars_sent": min(playbook["chars"], cfg.playbook_max_chars)}
    ref = {"campaign": campaign_facts(brief), "analysis": analysis, "pivots": json_safe(pivots),
           "highlights": json_safe(highlights), "memory": memory, "playbook": playbook_meta,
           "source_files": source_files,
           "dataset": {"folder": upload["filename"], "manifest_sha256": upload["sha256"],
                       "input_id": input_id, "kpi_table_id": table_id, "data_range": [analysis["as_of"]["data_start"],
                                                                                     analysis["as_of"]["data_end"]]},
           "source_upload": {"upload_id": upload["upload_id"], "filename": upload["filename"],
                             "sha256": upload["sha256"], "dataset_id": case["dataset_id"]},
           "brief_ios": json_safe(brief["ios"]), "brief_lines": json_safe(brief["line_items"]),
           "brief_guardrails": json_safe(brief["guardrails"])}
    ctx.update_params({"reference": ref})
    ctx.audit("optimization_context_loaded", "run", ctx.run_id,
              {"memory_rows": [r["memory_id"] for r in memory["rows"]], "memory_basis": memory["basis"],
               "playbook": playbook["file"]})
    ctx.done("loading_context", f"playbook {playbook['slides']} slides; memory {len(memory['rows'])} rows "
                                f"({memory['basis']})")

    # ---- model -------------------------------------------------------------------------------------------
    system = read_prompt("optimization_plan.md")
    payload = build_payload("optimization_plan", ref, playbook["text"][:cfg.playbook_max_chars], cfg, settings)
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    known = {l["line_item_id"] for l in analysis["line_items"]}
    ctx.start("calling_llm", f"provider {settings.llm_provider}")
    remaining = payload["constraints"]["remaining_budget_to_allocate"]
    body, result, call_ids = call_and_parse(ctx, system, user_text, "optimization_plan", known, cfg, remaining,
                                            analysis)
    for call_id in call_ids:
        add_link(ctx.engine, ctx.run_id, ctx.env, "kpi_table", table_id, "input_to_llm", "llm_call", call_id,
                 ctx.actor_id)
    plan, warnings = assemble(body, ref, provider_info(result), ctx.run_id, cfg, settings)
    ctx.done("parsing_llm_output", f"verdict {plan['verdict']['level']}; {len(plan['reasoning']['lines'])} reasoning "
                                   f"lines; {sum(len(io['line_items']) for io in plan['proposal']['insertion_orders'])} "
                                   f"line items re-allocated")

    # ---- validate and save --------------------------------------------------------------------------------
    ctx.start("validating", "budget totals, insertion orders, guardrails, citations")
    version, blocking, warnings = save_plan(ctx, plan, warnings, call_ids)
    if blocking:
        ctx.failed("validating", blocking[1])
        raise NeedsReview(blocking[0], blocking[1])
    ctx.done("validating", f"{len(warnings)} warning(s)")
    ctx.start("saved", f"plan v{version}")
    ctx.done("saved", f"plan v{version} stored")
    ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model, fallback=result.fallback)
    ctx.audit("plan_generated", "run", ctx.run_id, {"version": version, "provider": result.provider,
                                                     "fallback": result.fallback,
                                                     "verdict": plan["verdict"]["level"],
                                                     "code_signal": analysis["code_signal"],
                                                     "memory_cited": plan["reasoning"]["memory_refs"]})
