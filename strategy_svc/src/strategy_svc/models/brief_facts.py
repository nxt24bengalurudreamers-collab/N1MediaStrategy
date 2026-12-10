"""Brief facts snapshot for one strategy run (the strategy_brief_facts row; decision D-033, D-060).

Summary columns of the brief profile read by code, plus the profile and the sheet summary as JSON. Pure data: no I/O.
"""
from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class BriefFacts:
    run_id: str
    environment_id: str
    advertiser: str
    market: str
    currency: str
    objective: str
    total_budget: float
    io_count: int
    line_item_count: int
    facts: dict

    @classmethod
    def from_profile(cls, profile: dict, sheets: list[dict], run_id: str, environment_id: str, io_count: int,
                     lines_per_io: int) -> "BriefFacts":
        return cls(run_id=run_id, environment_id=environment_id, advertiser=str(profile.get("brand") or ""),
                   market=str(profile.get("market") or ""), currency=str(profile.get("currency") or ""),
                   objective=str(profile.get("objective") or ""), total_budget=float(profile.get("total_budget") or 0),
                   io_count=io_count, line_item_count=io_count * lines_per_io,
                   facts={"profile": profile, "sheets": sheets})

    def to_row(self, created_at: str) -> dict:
        return {"run_id": self.run_id, "environment_id": self.environment_id, "dataset_id": None,
                "advertiser": self.advertiser, "market": self.market, "currency": self.currency,
                "objective": self.objective, "total_budget": self.total_budget, "io_count": self.io_count,
                "line_item_count": self.line_item_count,
                "facts_json": json.dumps(self.facts, ensure_ascii=False, default=str), "created_at": created_at}
