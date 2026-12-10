"""Brief ingest: read the stored upload, parse the workbook, store the brief facts row for the run (decision D-033).

The parser itself (platform_svc.brief.parse_brief) is shared with optimization and is not copied here.
"""
from __future__ import annotations

from platform_svc.services.brief import parse_brief
from platform_svc.common.helpers import now_iso
from platform_svc.common.db import execute, fetch_one

from ..models.brief_facts import BriefFacts


def save_brief_facts(engine, facts: BriefFacts) -> None:
    """Write exactly one strategy_brief_facts row for the run. Delete-then-insert keeps a retried run to one row."""
    execute(engine, "DELETE FROM strategy_brief_facts WHERE run_id = :r", {"r": facts.run_id})
    execute(engine, "INSERT INTO strategy_brief_facts (run_id, environment_id, dataset_id, advertiser, market, currency, "
                    "objective, total_budget, io_count, line_item_count, facts_json, created_at) VALUES (:run_id, "
                    ":environment_id, :dataset_id, :advertiser, :market, :currency, :objective, :total_budget, "
                    ":io_count, :line_item_count, :facts_json, :created_at)", facts.to_row(now_iso()))


def ingest_brief(ctx) -> tuple[dict, dict, BriefFacts]:
    """Returns (upload row, parsed brief with date objects, brief facts snapshot). Stores the facts row."""
    upload = fetch_one(ctx.engine, "SELECT * FROM uploads WHERE upload_id = :u", {"u": ctx.upload_id})
    brief = parse_brief(ctx.read(upload["storage_uri"]))
    facts = BriefFacts.from_brief(brief, ctx.run_id, ctx.env)
    save_brief_facts(ctx.engine, facts)
    return upload, brief, facts
