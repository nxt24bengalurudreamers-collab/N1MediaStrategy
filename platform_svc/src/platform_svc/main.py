"""Platform container: uvicorn platform_svc.main:app (port from PLATFORM_PORT, see scripts/run_service.py).

Serves auth, environments, use cases, uploads (with the PII gate), feedback and the admin endpoints.
"""
from platform_svc.services.bootstrap import prepare
from platform_svc.api.http import create_service_app
from platform_svc.api.routes_platform import router as platform_router


def _startup() -> None:
    prepare()


app = create_service_app("platform_svc", "Media Strategy & Optimization Engine: platform API",
                         [platform_router], on_startup=_startup)
