"""API entry point: uvicorn platform_svc.main:app (12 section 2).

On start-up: apply migrations, load environments and seed users (passwords from environment variables),
mount the three API families, and serve the built front end if frontend_svc/dist exists.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth
from .common import ApiError, log_event, new_id
from .db import get_engine, migrate
from .routes_platform import router as platform_router
from .settings import PROJECT_ROOT, get_settings


def _envelope(status: int, code: str, message: str, request: Request, details: dict | None = None) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(status_code=status, content={"error": {
        "code": code, "message": message, "request_id": request_id, "trace_id": None, "details": details or {}}},
        headers={"X-Request-Id": request_id or ""})


def create_app() -> FastAPI:
    settings = get_settings()
    engine = get_engine(settings)
    applied = migrate(engine)
    seeded = auth.seed(engine, settings)
    log_event("startup", app_env=settings.app_env, migrations_applied=applied, seeded=seeded,
              llm_provider=settings.llm_provider, llm_fallback=settings.llm_fallback_provider,
              object_store="s3" if settings.store_is_s3 else "local")

    from strategy_svc.routes import router as strategy_router
    from optimization_svc.routes import router as optimization_router

    app = FastAPI(title="Media Strategy & Optimization Engine API", version="1.0.0-v1",
                  docs_url="/api/docs", openapi_url="/api/openapi.json")

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request.state.request_id = request.headers.get("x-request-id") or new_id("req")
        response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return _envelope(exc.status, exc.code, exc.message, request, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Input values are never echoed back: only the field locations and the rule that failed.
        fields = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "rule": e.get("type")}
                  for e in exc.errors()]
        return _envelope(422, "VALIDATION_FAILED", "the request is not valid", request, {"fields": fields})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log_event("unhandled_exception", error_type=type(exc).__name__,
                  path=request.url.path, request_id=getattr(request.state, "request_id", None))
        return _envelope(500, "INTERNAL_ERROR", "internal error; the request id identifies the log entry", request)

    app.include_router(platform_router)
    app.include_router(strategy_router)
    app.include_router(optimization_router)

    dist = PROJECT_ROOT / "frontend_svc" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
    return app


app = create_app()
