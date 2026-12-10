"""HTTP app builder shared by the four containers: request ids, the error envelope, /health (doc/api/09)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from platform_svc.common.helpers import ApiError, log_event, new_id
from platform_svc.common.settings import get_settings


def envelope(status: int, code: str, message: str, request: Request, details: dict | None = None) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(status_code=status, content={"error": {
        "code": code, "message": message, "request_id": request_id, "trace_id": None, "details": details or {}}},
        headers={"X-Request-Id": request_id or ""})


def create_service_app(service: str, title: str, routers: list[APIRouter],
                       on_startup: Callable[[], object] | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if on_startup is not None:
            on_startup()
        log_event("service_started", service=service)
        yield

    app = FastAPI(title=title, version="1.0.0-v1", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json")

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request.state.request_id = request.headers.get("x-request-id") or new_id("req")
        response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return envelope(exc.status, exc.code, exc.message, request, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Input values are never echoed back: only the field locations and the rule that failed.
        fields = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "rule": e.get("type")}
                  for e in exc.errors()]
        return envelope(422, "VALIDATION_FAILED", "the request is not valid", request, {"fields": fields})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log_event("unhandled_exception", service=service, error_type=type(exc).__name__, path=request.url.path,
                  request_id=getattr(request.state, "request_id", None))
        return envelope(500, "INTERNAL_ERROR", "internal error; the request id identifies the log entry", request)

    @app.get("/health", tags=["health"])
    def health():
        settings = get_settings()
        return {"service": service, "status": "ok", "app_env": settings.app_env,
                "llm_provider": settings.llm_provider if service != "platform_svc" else None}

    for router in routers:
        app.include_router(router)
    return app
