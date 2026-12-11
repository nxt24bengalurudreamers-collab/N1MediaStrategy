"""Strategy API: /api/strategy/v1 (doc/architecture/12 section 11).

The shared run routes (create, list, get, plan, versions, chat, approval, export) come from platform_svc.plan_runs.
This module adds the brief facts stored for a run, and the ML timing forecast tool (spec, model card, call).
"""
from __future__ import annotations

import json

from fastapi import Depends

from platform_svc.services.auth import Principal, current_principal
from platform_svc.common.helpers import ApiError
from platform_svc.common.db import fetch_one, get_engine
from platform_svc.services.plan_runs import build_router
from platform_svc.common.settings import get_settings

from ..export.excel import build_strategy_xlsx
from ..ml import tool as ml_tool
from ..ml.config import ml_config
from ..models.constants import SERVICE, STAGE_NAMES
from ..services.chat import run_chat
from ..services.pipeline import run_pipeline

router = build_router(
    service=SERVICE,
    stage_names=STAGE_NAMES,
    pipeline=run_pipeline,
    chat_handler=run_chat,
    excel_writer=build_strategy_xlsx,
    prepare_params=lambda settings, body: {},
)


@router.get("/runs/{run_id}/brief-facts")
def get_brief_facts(run_id: str, principal: Principal = Depends(current_principal)):
    engine = get_engine(get_settings())
    env = principal.active_environment_id
    if not fetch_one(engine, "SELECT run_id FROM runs WHERE run_id = :r AND environment_id = :e",
                     {"r": run_id, "e": env}):
        raise ApiError(404, "NOT_FOUND", "run not found in this environment")
    row = fetch_one(engine, "SELECT * FROM strategy_brief_facts WHERE run_id = :r AND environment_id = :e",
                    {"r": run_id, "e": env})
    if not row:
        raise ApiError(404, "NOT_FOUND", "brief facts not found for this run")
    row["facts"] = json.loads(row.pop("facts_json"))
    return row


@router.get("/ml/timing-forecast/spec")
def ml_tool_spec(principal: Principal = Depends(current_principal)):
    """The tool definition (OpenAI-compatible function format) and the active ML settings."""
    cfg = ml_config()
    return {"tool": ml_tool.TOOL_SPEC, "enabled": cfg.enabled, "models": list(cfg.models),
            "start_shift_max_days": cfg.shift_max_days, "min_uplift_pct": cfg.min_uplift_pct,
            "timeout_seconds": cfg.timeout_seconds}


@router.post("/ml/timing-forecast")
def ml_timing_forecast(body: dict, principal: Principal = Depends(current_principal)):
    """Run the ML timing forecast directly. Synthetic history only; no client data is stored."""
    result = ml_tool.run_tool(body)
    if result["status"] != "ok" and str(result.get("reason", "")).startswith("input:"):
        raise ApiError(422, "ML_INPUT_INVALID", result["reason"][len("input: "):])
    if result["status"] != "ok":
        raise ApiError(503, "ML_UNAVAILABLE", result.get("reason") or "the ML forecast is unavailable")
    return result
