"""Optimization API: /api/optimization/v1 (doc/architecture/12 section 11; doc/data/optimization_campaign_folder_v1.md).

Run routes (create, list, status, plan, versions, chat, approval, export) come from platform_svc.plan_runs.build_router.
This module adds:
  GET  /campaign-folders                       the campaign folders this environment may use (with a brief)
  POST /campaign-folders/{folder_id}/select    PII scan, hash and record the folder; returns the upload_id to run
  GET  /runs/{run_id}/pivots                   the daily pivot tables of a run
  GET  /runs/{run_id}/analysis-summary         the one analysis summary row of a run
All reads and writes are limited to the caller's active environment.
"""
from __future__ import annotations

import json

from fastapi import Depends, Request

from platform_svc.common.db import execute, fetch_one, get_engine
from platform_svc.common.helpers import ApiError, new_id, now_iso
from platform_svc.services.audit import audit_event
from platform_svc.services.auth import Principal, current_principal
from platform_svc.services.plan_runs import build_router
from platform_svc.services.usecases import for_environment
from platform_svc.common.settings import get_settings

from ..export.excel import build_optimization_xlsx
from ..ingest.campaign_folder import csv_files, folder_id_of, list_folders, manifest, pii_findings, read_brief
from ..models.constants import SERVICE, STAGE_NAMES
from ..services.chat import run_chat
from ..services.pipeline import prepare_params, run_pipeline

router = build_router(
    service=SERVICE,
    stage_names=STAGE_NAMES,
    pipeline=run_pipeline,
    chat_handler=run_chat,
    excel_writer=build_optimization_xlsx,
    prepare_params=prepare_params,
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


@router.get("/runs/{run_id}/pivots")
def pivots(run_id: str, principal: Principal = Depends(current_principal)):
    engine = get_engine(get_settings())
    run = fetch_one(engine, "SELECT params_json FROM runs WHERE run_id = :r AND environment_id = :e AND service = :s",
                    {"r": run_id, "e": principal.active_environment_id, "s": SERVICE})
    if not run:
        raise ApiError(404, "NOT_FOUND", "run not found in this environment")
    params = json.loads(run["params_json"] or "{}")
    return {"items": params.get("pivots", [])}


@router.get("/runs/{run_id}/analysis-summary")
def analysis_summary(run_id: str, principal: Principal = Depends(current_principal)):
    """The one summary row written after the analysis stage. 404 when the run has none (it failed earlier)."""
    engine = get_engine(get_settings())
    row = fetch_one(engine, "SELECT * FROM optimization_run_summary WHERE run_id = :r AND environment_id = :e",
                    {"r": run_id, "e": principal.active_environment_id})
    if not row:
        raise ApiError(404, "NOT_FOUND", "analysis summary not found in this environment")
    row["quadrant_counts"] = json.loads(row.pop("quadrant_counts_json"))
    return row
