"""Optimization container: uvicorn optimization_svc.main:app (port from OPTIMIZATION_PORT, see scripts/run_service.py).

The daily file is uploaded through the platform (PII gate, storage). This app takes the upload_id, runs the pipeline
in a background thread, and serves the plan, chat, approval and Excel export. At start-up, runs left queued or
running by a stopped process are marked failed with INTERRUPTED.
"""
from platform_svc.api.http import create_service_app
from platform_svc.services.plan_runs import recover_interrupted

from .api.routes import router
from .models.constants import SERVICE

app = create_service_app(
    service="optimization_svc",
    title="Media Strategy & Optimization Engine: optimization API",
    routers=[router],
    on_startup=lambda: recover_interrupted(SERVICE),
)
