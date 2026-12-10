"""Start-up work for the platform: apply migrations for every service folder, load environments and seed users.

Idempotent. Only the platform process runs it at start-up (start.bat starts the platform first).
"""
from __future__ import annotations

from platform_svc.services import auth
from platform_svc.common.helpers import log_event
from platform_svc.common.db import get_engine, migrate
from platform_svc.common.settings import Settings, get_settings


def prepare(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    engine = get_engine(settings)
    applied = migrate(engine)
    seeded = auth.seed(engine, settings)
    log_event("bootstrap", migrations_applied=applied, seeded_users=seeded["seeded_users"],
              users_without_password=seeded["skipped_no_password"])
    return {"migrations_applied": applied, **seeded}
