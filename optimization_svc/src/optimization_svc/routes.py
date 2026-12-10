"""Optimization API: /api/optimization/v1 (12 section 11). Shared run routes come from platform_svc.plan_runs."""
import json

from fastapi import Depends

from platform_svc.auth import Principal, current_principal
from platform_svc.common import ApiError
from platform_svc.db import fetch_one, get_engine
from platform_svc.plan_runs import build_router
from platform_svc.settings import get_settings

from . import pipeline
from .excel import build_optimization_xlsx

router = build_router(
    service=pipeline.SERVICE,
    stage_names=pipeline.STAGE_NAMES,
    pipeline=pipeline.run_pipeline,
    chat_handler=pipeline.run_chat,
    excel_writer=build_optimization_xlsx,
    prepare_params=pipeline.prepare_params,
)


@router.get("/runs/{run_id}/pivots")
def pivots(run_id: str, principal: Principal = Depends(current_principal)):
    engine = get_engine(get_settings())
    run = fetch_one(engine, "SELECT params_json FROM runs WHERE run_id = :r AND environment_id = :e AND service = :s",
                    {"r": run_id, "e": principal.active_environment_id, "s": pipeline.SERVICE})
    if not run:
        raise ApiError(404, "NOT_FOUND", "run not found in this environment")
    params = json.loads(run["params_json"] or "{}")
    return {"items": params.get("pivots", [])}
