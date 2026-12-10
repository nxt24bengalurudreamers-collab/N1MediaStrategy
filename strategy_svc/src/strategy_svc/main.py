"""Strategy container: uvicorn strategy_svc.main:app (port from STRATEGY_PORT, see scripts/run_service.py).

Serves the strategy run API. The platform process applies migrations at start-up. On start, this service marks runs
that a stopped process left queued or running as failed (INTERRUPTED). Importing this module only builds the app.
"""
from platform_svc.api.http import create_service_app
from platform_svc.services.plan_runs import recover_interrupted

from .api.routes import router

app = create_service_app(service="strategy_svc", title="Media Strategy & Optimization Engine: strategy API",
                         routers=[router], on_startup=lambda: recover_interrupted("strategy"))
