"""Historical optimization memory (doc/data/optimization_memory_v1.md, decision D-079).

Table optimization_memory (migration optimization_svc/0003). The first time the table is empty it is seeded from the
synthetic CSV (OPTIMIZATION_MEMORY_SEED_FILE, 50 rows). Every approved optimization run adds one row: brand, domain,
period, checkpoint day, the KPI snapshot, the situation, the action taken and the reasoning, plus the planner's notes.

Fetch, first round: rows whose domain or subdomain equals the brief vertical (case-insensitive). No hit: rows whose
domain or subdomain words appear in the brief text. Rank: same subdomain, same objective, nearest checkpoint, newest.
"""
from __future__ import annotations

import csv
import json
import re
import threading

from platform_svc.common.db import execute, fetch_all, fetch_one
from platform_svc.common.helpers import new_id, now_iso

from ..config import OptimizationConfig, resolve

_seed_lock = threading.Lock()
FIELDS = ("memory_id", "source", "environment_id", "run_id", "approval_id", "plan_version", "brand_name",
          "company_name", "domain", "subdomain", "market", "objective", "channel", "campaign_name", "period_start",
          "period_end", "flight_days", "checkpoint_day", "checkpoint_label", "total_budget", "currency",
          "spend_to_date", "pacing_pct", "kpi_snapshot_json", "situation", "action_taken", "reasoning", "outcome",
          "planner_notes", "verdict_level", "approved_by", "created_at")


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _insert(engine, row: dict) -> None:
    values = {f: row.get(f) for f in FIELDS}
    execute(engine, f"INSERT INTO optimization_memory ({', '.join(FIELDS)}) VALUES "
                    f"({', '.join(':' + f for f in FIELDS)})", values)


def ensure_seeded(engine, cfg: OptimizationConfig) -> int:
    """Load the seed CSV when the table has no seed rows. Returns the number of rows inserted (0 when done before)."""
    with _seed_lock:
        if fetch_one(engine, "SELECT memory_id FROM optimization_memory WHERE source = 'synthetic_seed' LIMIT 1"):
            return 0
        path = resolve(cfg.memory_seed_file)
        if not path.exists():
            return 0
        count = 0
        with path.open(encoding="utf-8") as fh:
            for rec in csv.DictReader(fh):
                rec["kpi_snapshot_json"] = rec.pop("kpi_snapshot", "[]")
                for k in ("flight_days", "checkpoint_day"):
                    rec[k] = int(rec[k]) if rec.get(k) else None
                for k in ("total_budget", "spend_to_date", "pacing_pct"):
                    rec[k] = float(rec[k]) if rec.get(k) else None
                _insert(engine, rec)
                count += 1
        return count


def _view(row: dict) -> dict:
    out = {k: row[k] for k in FIELDS if k not in ("kpi_snapshot_json",)}
    out["kpi_snapshot"] = json.loads(row.get("kpi_snapshot_json") or "[]")
    return out


def all_rows(engine) -> list[dict]:
    return [_view(r) for r in fetch_all(engine, "SELECT * FROM optimization_memory ORDER BY created_at DESC")]


def fetch_similar(engine, brief: dict, brief_text: str, checkpoint_day: int, max_rows: int,
                  domain: str | None, subdomain: str | None, environment_id: str | None = None) -> dict:
    """Tenant isolation: only seed rows (shared, fictional) and pipeline rows of the caller's environment."""
    rows = [r for r in all_rows(engine) if r["source"] == "synthetic_seed" or r["environment_id"] == environment_id]
    wanted = [w for w in (_norm(domain), _norm(subdomain)) if w]
    hits = [r for r in rows if _norm(r["domain"]) in wanted or _norm(r["subdomain"]) in wanted]
    basis = "brief vertical equals a memory domain or subdomain"
    text = f" {_norm(brief_text)} "
    if not hits:
        hits = [r for r in rows if f" {_norm(r['domain'])} " in text or
                (r["subdomain"] and f" {_norm(r['subdomain'])} " in text)]
        basis = "memory domain or subdomain named in the brief"
    if not hits:
        return {"basis": "no memory domain matches this campaign", "domain": domain, "rows": []}
    objective = _norm(brief.get("objective"))

    def rank(r: dict):
        return (_norm(r["subdomain"]) not in wanted and f" {_norm(r['subdomain'])} " not in text,
                _norm(r["objective"]) != objective,
                abs((r["checkpoint_day"] or 0) - checkpoint_day),
                "" if r["source"] == "pipeline" else "z")  # pipeline rows (real approvals) before seed rows on ties
    hits.sort(key=lambda r: r["created_at"] or "", reverse=True)
    hits.sort(key=rank)
    return {"basis": basis, "domain": domain, "subdomain": subdomain, "rows": hits[:max_rows]}


def add_from_run(engine, plan: dict, approval: dict, planner_notes: str) -> str:
    """One memory row for an approved optimization plan. Returns the memory_id."""
    camp, analysis = plan["campaign"], plan["analysis_to_date"]
    c = analysis["campaign"]
    snapshot = [{"line_item": l["name"], "kpi": l["kpi"]["name"], "target": l["kpi"]["target"],
                 "actual": l["kpi"]["actual_to_date"], "index": l["kpi"]["index_to_date"],
                 "pacing_pct": l["pacing_pct"], "line_type": l["type"]} for l in analysis["line_items"]]
    proposal = plan["proposal"]
    moves = [f"{li['name']}: remaining {li['baseline_remaining']:,.0f} -> {li['new_remaining']:,.0f} "
             f"({li['change_pct']:+.1f}%)" for io in proposal["insertion_orders"] for li in io["line_items"]
             if abs(li["change_pct"]) >= 0.05]
    action = (plan["verdict"]["headline"] + " " + ("Budget moves: " + "; ".join(moves) + "." if moves
                                                    else "No budget moved between line items.")
              + (" Other changes: " + "; ".join(r["change"] for r in proposal.get("dimension_actions", [])[:5]) + "."
                 if proposal.get("dimension_actions") else ""))
    situation = (f"Day {analysis['as_of']['days_elapsed']} of {analysis['as_of']['flight_days']}: spend "
                 f"{c['spend_to_date']:,.0f} of {c['budget']:,.0f} {camp['currency']} (pacing {c['pacing_pct']}%). "
                 + " ".join(plan["analysis_summary"].get("summary_lines", [])[:3]))
    memory_id = new_id("om")
    _insert(engine, {
        "memory_id": memory_id, "source": "pipeline", "environment_id": approval.get("environment_id"),
        "run_id": plan["plan_meta"]["run_id"], "approval_id": approval.get("approval_id"),
        "plan_version": plan["plan_meta"]["version"], "brand_name": camp.get("advertiser") or "unknown",
        "company_name": camp.get("advertiser"), "domain": camp.get("vertical") or "unknown",
        "subdomain": camp.get("subdomain"), "market": camp.get("market"), "objective": camp.get("objective"),
        "channel": "programmatic", "campaign_name": camp.get("campaign_name"),
        "period_start": camp.get("flight_start"), "period_end": camp.get("flight_end"),
        "flight_days": analysis["as_of"]["flight_days"], "checkpoint_day": analysis["as_of"]["days_elapsed"],
        "checkpoint_label": f"day {analysis['as_of']['days_elapsed']} of {analysis['as_of']['flight_days']}",
        "total_budget": c["budget"], "currency": camp.get("currency"), "spend_to_date": c["spend_to_date"],
        "pacing_pct": c["pacing_pct"], "kpi_snapshot_json": json.dumps(snapshot, default=str),
        "situation": situation[:4000], "action_taken": action[:4000],
        "reasoning": " ".join(plan["reasoning"]["lines"])[:6000], "outcome": None,
        "planner_notes": (planner_notes or "")[:4000] or None, "verdict_level": plan["verdict"]["level"],
        "approved_by": approval.get("approved_by"), "created_at": now_iso(),
    })
    return memory_id
