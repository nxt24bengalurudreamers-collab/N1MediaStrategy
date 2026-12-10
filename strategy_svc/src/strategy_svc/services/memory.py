"""Historical memory fetch, first round: domain match (decision D-061).

1. Domains hit: memory rows whose domain or subdomain equals the brief domain or subdomain (case-insensitive).
2. No hit: memory domains or subdomains whose words appear in the brief text (for example "Snacks" in a brand name).
3. Rank the rows of the hit domains: same subdomain first, then the newest end date. Keep at most max_rows.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd

from platform_svc.common.helpers import ApiError

from .config import resolve

COLUMNS = ["campaign_id", "company_name", "brand_name", "domain", "subdomain", "market", "objective", "start_date",
           "end_date", "duration_days", "total_budget", "currency", "allocation_matrix_pct", "top_kpis",
           "kpi_results", "learnings"]


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


@lru_cache(maxsize=4)
def _load(path_text: str, mtime: float) -> tuple[dict, ...]:
    frame = pd.read_excel(Path(path_text), sheet_name="historical_memory")
    missing = [c for c in COLUMNS if c not in frame.columns]
    if missing:
        raise ApiError(500, "MEMORY_INVALID", f"memory table is missing columns: {', '.join(missing)}")
    rows = []
    for record in frame[COLUMNS].to_dict(orient="records"):
        for key in ("start_date", "end_date"):
            value = record[key]
            record[key] = value.date().isoformat() if hasattr(value, "date") else str(value)
        record["duration_days"] = int(record["duration_days"])
        record["total_budget"] = float(record["total_budget"])
        record["allocation_matrix_pct"] = json.loads(record["allocation_matrix_pct"])
        rows.append(record)
    return tuple(rows)


def load_memory(memory_file: str) -> list[dict]:
    path = resolve(memory_file)
    if not path.exists():
        raise ApiError(500, "MEMORY_MISSING", "the memory table set in STRATEGY_MEMORY_FILE was not found")
    return [dict(r) for r in _load(str(path), path.stat().st_mtime)]


def benchmark(campaigns: list[dict], objective) -> dict:
    """Average allocation matrix (percent) of the fetched campaigns, and of those with the brief's objective.

    Computed by code for the analysed layer; the model sees it as evidence, not as an answer.
    """
    def average(items: list[dict]) -> dict | None:
        if not items:
            return None
        matrices = [c["allocation_matrix_pct"] for c in items]
        channels = matrices[0].keys()
        stages = next(iter(matrices[0].values())).keys()
        cells = {ch: {st: round(sum(m[ch][st] for m in matrices) / len(matrices), 2) for st in stages}
                 for ch in channels}
        return {"campaigns": len(items), "matrix_pct": cells,
                "channel_totals_pct": {ch: round(sum(cells[ch].values()), 2) for ch in channels}}

    same = [c for c in campaigns if _norm(c["objective"]) == _norm(objective)]
    return {"all_fetched": average(campaigns), "same_objective": average(same), "objective": objective}


def fetch(rows: list[dict], profile: dict, brief_text: str, max_rows: int) -> dict:
    """Returns {basis, domain_value, domains, campaigns, benchmark}. campaigns is empty when nothing matches."""
    wanted = [_norm(profile.get("domain")), _norm(profile.get("subdomain"))]
    wanted = [w for w in wanted if w]
    domains = {r["domain"] for r in rows if _norm(r["domain"]) in wanted or _norm(r["subdomain"]) in wanted}
    basis = "brief domain equals a memory domain or subdomain"
    text = f" {_norm(brief_text)} "
    if not domains:
        domains = {r["domain"] for r in rows
                   if f" {_norm(r['domain'])} " in text or f" {_norm(r['subdomain'])} " in text}
        basis = "memory domain or subdomain named in the brief text"
    if not domains:
        return {"basis": "no memory domain matches this brief", "domain_value": profile.get("domain"),
                "domains": [], "campaigns": [], "benchmark": benchmark([], profile.get("objective"))}

    def same_sub(r: dict) -> bool:
        sub = _norm(r["subdomain"])
        return sub in wanted or f" {sub} " in text

    hits = [r for r in rows if r["domain"] in domains]
    hits.sort(key=lambda r: r["end_date"], reverse=True)
    hits.sort(key=lambda r: not same_sub(r))   # stable: same subdomain first, newest first inside each group
    chosen = hits[:max_rows]
    return {"basis": basis, "domain_value": profile.get("domain"), "domains": sorted(domains), "campaigns": chosen,
            "benchmark": benchmark(chosen, profile.get("objective"))}
