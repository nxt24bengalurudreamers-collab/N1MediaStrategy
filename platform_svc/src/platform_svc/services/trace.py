"""Provenance links between the objects of a run (decision D-054, doc/data/optimization_campaign_folder_v1.md section 6).

Each link says: source object, relation, target object. Used by the platform (upload, run, chat, approval, export)
and by each service (inputs, data frames, KPI table, LLM calls, plan versions).
"""
from __future__ import annotations

from sqlalchemy.engine import Engine

from platform_svc.common.db import execute
from platform_svc.common.helpers import new_id, now_iso


def add_link(engine: Engine, run_id: str, environment_id: str, source_type: str, source_id: str, relation: str,
             target_type: str, target_id: str, actor_id: str | None = None) -> str:
    link_id = new_id("lnk")
    execute(engine,
            "INSERT INTO trace_links (link_id, run_id, environment_id, source_type, source_id, relation, target_type, "
            "target_id, actor_user_id, created_at) VALUES (:id, :r, :e, :st, :si, :rel, :tt, :ti, :a, :t)",
            {"id": link_id, "r": run_id, "e": environment_id, "st": source_type, "si": source_id, "rel": relation,
             "tt": target_type, "ti": target_id, "a": actor_id, "t": now_iso()})
    return link_id
