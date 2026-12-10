"""Optimization API: /api/optimization/v1 (doc/architecture/12 section 11).

Run routes (create, list, status, plan, versions, chat, approval, export) come from platform_svc.plan_runs.build_router.
This module adds two reads for a run: its daily pivot tables and its analysis summary row. Both are limited to the
caller's active environment.
"""
from __future__ import annotations

import json

from fastapi import Depends

from platform_svc.services.auth import Principal, current_principal
from platform_svc.common.helpers import ApiError
from platform_svc.common.db import fetch_one, get_engine
from platform_svc.services.plan_runs import build_router
from platform_svc.common.settings import get_settings

from ..export.excel import build_optimization_xlsx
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
