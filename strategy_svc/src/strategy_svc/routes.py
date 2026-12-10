"""Strategy API: /api/strategy/v1 (12 section 11). The shared run routes come from platform_svc.plan_runs."""
from platform_svc.plan_runs import build_router

from . import pipeline
from .excel import build_strategy_xlsx

router = build_router(
    service=pipeline.SERVICE,
    stage_names=pipeline.STAGE_NAMES,
    pipeline=pipeline.run_pipeline,
    chat_handler=pipeline.run_chat,
    excel_writer=build_strategy_xlsx,
    prepare_params=lambda settings, body: {},
)
