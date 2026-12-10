"""Brief ingest: read the stored upload, extract every worksheet, read the profile, store the brief facts row.

Used by the pipeline (first read) and by the chat and the Excel writer (re-read of the same stored file).
"""
from __future__ import annotations

from platform_svc.common.db import execute, fetch_one
from platform_svc.common.helpers import now_iso

from ..models.brief_facts import BriefFacts
from .extractors import BriefExtract, extract
from .profile import read_profile


def save_brief_facts(engine, facts: BriefFacts) -> None:
    """Write exactly one strategy_brief_facts row for the run. Delete-then-insert keeps a retried run to one row."""
    execute(engine, "DELETE FROM strategy_brief_facts WHERE run_id = :r", {"r": facts.run_id})
    execute(engine, "INSERT INTO strategy_brief_facts (run_id, environment_id, dataset_id, advertiser, market, currency, "
                    "objective, total_budget, io_count, line_item_count, facts_json, created_at) VALUES (:run_id, "
                    ":environment_id, :dataset_id, :advertiser, :market, :currency, :objective, :total_budget, "
                    ":io_count, :line_item_count, :facts_json, :created_at)", facts.to_row(now_iso()))


def source_upload(ctx) -> dict:
    upload = fetch_one(ctx.engine, "SELECT * FROM uploads WHERE upload_id = :u", {"u": ctx.upload_id})
    return {"upload_id": upload["upload_id"], "filename": upload["filename"], "sha256": upload["sha256"],
            "storage_uri": upload["storage_uri"]}


def read_brief(read_bytes, upload: dict) -> BriefExtract:
    """read_bytes(uri) -> bytes (RunContext.read or ObjectStore.get)."""
    return extract(upload["filename"], read_bytes(upload["storage_uri"]))


def ingest_brief(ctx, io_count: int, lines_per_io: int) -> tuple[dict, BriefExtract, dict]:
    """Returns (source upload, extract, profile). Stores the facts row."""
    upload = source_upload(ctx)
    brief = read_brief(ctx.read, upload)
    profile = read_profile(brief)
    sheets = [s.summary() for s in brief.sheets]
    save_brief_facts(ctx.engine, BriefFacts.from_profile(profile, sheets, ctx.run_id, ctx.env, io_count, lines_per_io))
    return upload, brief, profile
