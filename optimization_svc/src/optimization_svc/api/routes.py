"""Optimization API: /api/optimization/v1 (doc/api/optimization_v1_api.md).

Run routes (create, list, status, plan, versions, chat, approval preview, approval, export) come from
platform_svc.plan_runs.build_router. On approval, on_approved adds one row to the optimization memory.
This module adds:
  GET  /campaign-folders                       campaign folders this environment may use (with a brief)
  POST /campaign-folders/{folder_id}/select    PII scan, hash and record the folder; returns the upload_id to run
  GET  /runs/{run_id}/pivots                   the dimension pivot tables (creative, device, geography) of a run
  GET  /runs/{run_id}/analysis                 the analysis-to-date row and document of a run
  GET  /runs/{run_id}/trace                    every provenance link of a run (files, pivots, memory, LLM, versions)
  GET  /runs/{run_id}/memory                   memory rows used by the run and the row its approval added
  GET  /memory                                 the historical optimization memory (filter by domain)
All reads and writes are limited to the caller's active environment (memory seed rows are shared reference data).
"""
from __future__ import annotations

import json

from fastapi import Depends, Request

from platform_svc.common.db import execute, fetch_all, fetch_one, get_engine
from platform_svc.common.helpers import ApiError, new_id, now_iso
from platform_svc.services.audit import audit_event
from platform_svc.services.auth import Principal, current_principal
from platform_svc.services.plan_runs import build_router
from platform_svc.services.trace import add_link
from platform_svc.services.usecases import for_environment
from platform_svc.common.settings import get_settings

from ..config import optimization_config
from ..export.excel import build_optimization_xlsx
from ..ingest.campaign_folder import csv_files, folder_id_of, list_folders, manifest, pii_findings, read_brief
from ..models.constants import SERVICE, STAGE_NAMES
from ..services.chat import run_chat
from ..services.memory import add_from_run, all_rows, ensure_seeded
from ..services.pipeline import prepare_params, run_pipeline


def on_approved(ctx, plan: dict, approval: dict) -> dict:
    """Add one memory row for the approved plan (with the planner's chat messages and approval comment)."""
    messages = fetch_all(ctx.engine, "SELECT content FROM chat_messages WHERE run_id = :r AND role = 'user' "
                                     "ORDER BY created_at", {"r": ctx.run_id})
    notes = [m["content"] for m in messages] + ([f"Approval comment: {approval['comment']}"] if approval.get("comment") else [])
    ensure_seeded(ctx.engine, optimization_config())
    memory_id = add_from_run(ctx.engine, plan, approval, " | ".join(notes))
    add_link(ctx.engine, ctx.run_id, ctx.env, "approval", approval["approval_id"], "added_memory",
             "optimization_memory", memory_id, ctx.actor_id)
    ctx.audit("memory_row_added", "optimization_memory", memory_id,
              {"approval_id": approval["approval_id"], "plan_version": approval["plan_version"],
               "verdict": plan["verdict"]["level"], "planner_notes": len(notes)})
    return {"memory_id": memory_id}


router = build_router(
    service=SERVICE,
    stage_names=STAGE_NAMES,
    pipeline=run_pipeline,
    chat_handler=run_chat,
    excel_writer=build_optimization_xlsx,
    prepare_params=prepare_params,
    on_approved=on_approved,
)


@router.get("/campaign-folders")
def campaign_folders(principal: Principal = Depends(current_principal)):
    """Campaign folders under the data root that this environment may use. Brief facts are read from each folder."""
    settings = get_settings()
    cases = {c["dataset_id"]: c for c in for_environment(settings, principal.active_environment_id, SERVICE)}
    items = []
    for folder in list_folders(settings.campaign_root):
        folder_id = folder_id_of(folder.name)
        case = cases.get(folder_id)
        if case is None:
            continue
        brief, _, brief_name = read_brief(folder)
        items.append({"folder_id": folder_id, "folder_name": folder.name, "use_case_id": case["use_case_id"],
                      "label": case["label"], "brief_file": brief_name, "advertiser": brief["advertiser"],
                      "market": brief["market"], "objective": brief["objective"], "csv_files": len(csv_files(folder))})
    return {"items": items}


@router.post("/campaign-folders/{folder_id}/select", status_code=201)
def select_campaign_folder(folder_id: str, request: Request, principal: Principal = Depends(current_principal)):
    """Record the folder as an input of this user: PII scan of every CSV, file hashes, brief facts. Run it next."""
    settings = get_settings()
    engine = get_engine(settings)
    env = principal.active_environment_id
    case = next((c for c in for_environment(settings, env, SERVICE) if c["dataset_id"] == folder_id), None)
    if case is None:
        raise ApiError(404, "NOT_FOUND", "campaign folder is not enabled for this environment")
    folder = next((f for f in list_folders(settings.campaign_root) if folder_id_of(f.name) == folder_id), None)
    if folder is None:
        raise ApiError(404, "NOT_FOUND", "campaign folder is not on the server")
    info = manifest(folder)
    brief, _, brief_name = read_brief(folder)
    findings: dict[str, list[dict]] = {}
    if settings.pii_scan_on_upload:
        for item in info["files"]:
            if item["kind"] != "csv":
                continue
            hits = pii_findings((folder / item["file_name"]).read_bytes(), item["file_name"])
            if hits:
                findings[item["file_name"]] = hits
    upload_id, input_id = new_id("upl"), new_id("inp")
    request_id = getattr(request.state, "request_id", None)
    excluded = sorted(findings)
    execute(engine,
            "INSERT INTO uploads (upload_id, environment_id, use_case_id, service, filename, size_bytes, sha256, "
            "storage_uri, pii_status, pii_findings, uploaded_by, created_at) VALUES (:id, :e, :uc, :s, :f, :n, :h, "
            ":uri, :ps, :pf, :by, :t)",
            {"id": upload_id, "e": env, "uc": case["use_case_id"], "s": SERVICE, "f": folder.name,
             "n": info["size_bytes"], "h": info["manifest_sha256"], "uri": str(folder),
             "ps": "files_excluded" if excluded else "clean", "pf": json.dumps(findings, default=str),
             "by": principal.user_id, "t": now_iso()})
    brief_entry = next(f for f in info["files"] if f["kind"] == "brief")
    execute(engine,
            "INSERT INTO optimization_inputs (input_id, upload_id, environment_id, selected_by, campaign_folder_id, "
            "folder_name, folder_uri, brief_file_name, brief_sha256, objective, manifest_sha256, file_count, excluded_files_json, created_at) "
            "VALUES (:id, :up, :e, :by, :cf, :fn, :uri, :bf, :bs, :obj, :ms, :fc, :ex, :t)",
            {"id": input_id, "up": upload_id, "e": env, "by": principal.user_id, "cf": folder_id,
             "fn": folder.name, "uri": str(folder), "bf": brief_name, "bs": brief_entry["sha256"],
             "obj": brief["objective"], "ms": info["manifest_sha256"], "fc": len(info["files"]),
             "ex": json.dumps(excluded), "t": now_iso()})
    audit_event(engine, env, principal.user_id, "campaign_folder_selected", "upload", upload_id, request_id,
                {"folder_id": folder_id, "input_id": input_id, "manifest_sha256": info["manifest_sha256"],
                 "files": len(info["files"]), "objective": brief["objective"], "excluded_files": excluded})
    return {"upload_id": upload_id, "input_id": input_id, "folder_id": folder_id, "folder_name": folder.name,
            "use_case_id": case["use_case_id"], "label": case["label"], "brief_file": brief_name,
            "objective": brief["objective"], "manifest_sha256": info["manifest_sha256"],
            "file_count": len(info["files"]), "files": [f["file_name"] for f in info["files"]],
            "pii_status": "files_excluded" if excluded else "clean", "excluded_files": excluded}


def _run_params(run_id: str, principal: Principal) -> dict:
    engine = get_engine(get_settings())
    run = fetch_one(engine, "SELECT params_json FROM runs WHERE run_id = :r AND environment_id = :e AND service = :s",
                    {"r": run_id, "e": principal.active_environment_id, "s": SERVICE})
    if not run:
        raise ApiError(404, "NOT_FOUND", "run not found in this environment")
    return json.loads(run["params_json"] or "{}")


@router.get("/runs/{run_id}/pivots")
def pivots(run_id: str, principal: Principal = Depends(current_principal)):
    """Pivot file metadata and the pivot tables (one per dimension) with their KPIs."""
    params = _run_params(run_id, principal)
    ref = params.get("reference") or {}
    return {"items": params.get("pivots", []), "kpi_table_id": params.get("kpi_table_id"),
            "pivots": ref.get("pivots", {}), "highlights": ref.get("highlights", [])}


@router.get("/runs/{run_id}/analysis")
def analysis(run_id: str, principal: Principal = Depends(current_principal)):
    """The optimization_analysis row and the full analysis-to-date document. 404 before the analysis stage."""
    engine = get_engine(get_settings())
    row = fetch_one(engine, "SELECT * FROM optimization_analysis WHERE run_id = :r AND environment_id = :e",
                    {"r": run_id, "e": principal.active_environment_id})
    if not row:
        raise ApiError(404, "NOT_FOUND", "analysis not found in this environment")
    ref = _run_params(run_id, principal).get("reference") or {}
    return {"summary": row, "analysis_to_date": ref.get("analysis")}


@router.get("/runs/{run_id}/trace")
def trace(run_id: str, principal: Principal = Depends(current_principal)):
    """Every provenance link of the run, oldest first (source --relation--> target)."""
    _run_params(run_id, principal)
    rows = fetch_all(get_engine(get_settings()),
                     "SELECT link_id, source_type, source_id, relation, target_type, target_id, actor_user_id, "
                     "created_at FROM trace_links WHERE run_id = :r AND environment_id = :e ORDER BY created_at, link_id",
                     {"r": run_id, "e": principal.active_environment_id})
    return {"run_id": run_id, "items": rows}


@router.get("/runs/{run_id}/memory")
def run_memory(run_id: str, principal: Principal = Depends(current_principal)):
    params = _run_params(run_id, principal)
    engine = get_engine(get_settings())
    added = fetch_all(engine, "SELECT memory_id, approval_id, plan_version, verdict_level, created_at FROM "
                              "optimization_memory WHERE run_id = :r AND environment_id = :e",
                      {"r": run_id, "e": principal.active_environment_id})
    memory = (params.get("reference") or {}).get("memory") or {}
    return {"basis": memory.get("basis"), "used": memory.get("rows", []), "added": added}


@router.get("/memory")
def memory(domain: str | None = None, limit: int = 100, principal: Principal = Depends(current_principal)):
    """Seed rows (shared reference data) and the rows added by approvals in the caller's environment."""
    engine = get_engine(get_settings())
    ensure_seeded(engine, optimization_config())
    rows = [r for r in all_rows(engine)
            if r["source"] == "synthetic_seed" or r["environment_id"] == principal.active_environment_id]
    if domain:
        rows = [r for r in rows if domain.lower() in (r["domain"] or "").lower()
                or domain.lower() in (r["subdomain"] or "").lower()]
    return {"count": len(rows), "items": rows[:min(max(limit, 1), 500)]}
