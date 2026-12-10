"""Audit trail writer (12 section 9). Append-only: this module never updates or deletes rows."""
from __future__ import annotations

import json

from sqlalchemy.engine import Engine

from platform_svc.common.helpers import log_event, new_id, now_iso
from platform_svc.common.db import execute


def audit_event(engine: Engine, environment_id: str | None, actor_user_id: str | None, action: str,
                entity_type: str, entity_id: str | None, request_id: str | None, detail: dict | None) -> None:
    execute(engine,
            "INSERT INTO audit_events (event_id, environment_id, actor_user_id, action, entity_type, entity_id, "
            "request_id, detail_json, created_at) VALUES (:id, :env, :actor, :action, :etype, :eid, :rid, :detail, :t)",
            {"id": new_id("aud"), "env": environment_id, "actor": actor_user_id, "action": action,
             "etype": entity_type, "eid": entity_id, "rid": request_id,
             "detail": json.dumps(detail or {}, default=str), "t": now_iso()})
    log_event("audit", action=action, environment_id=environment_id, entity_type=entity_type, entity_id=entity_id)
