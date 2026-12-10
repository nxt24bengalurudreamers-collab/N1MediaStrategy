"""Brief facts snapshot for one strategy run (the strategy_brief_facts row; decision D-033).

Holds the summary columns that are stored for the run, plus the whole parsed brief as JSON-safe data (dates as ISO
text). The pipeline and the chat both read the brief through this object. Pure data: no I/O.
"""
from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class BriefFacts:
    run_id: str
    environment_id: str
    dataset_id: str | None
    advertiser: str
    market: str
    currency: str
    objective: str
    total_budget: float
    io_count: int
    line_item_count: int
    brief: dict

    @classmethod
    def from_brief(cls, brief: dict, run_id: str, environment_id: str) -> "BriefFacts":
        safe = json.loads(json.dumps(brief, default=str))
        return cls(run_id=run_id, environment_id=environment_id, dataset_id=safe.get("dataset_id"),
                   advertiser=safe["advertiser"], market=safe["market"], currency=safe["currency"],
                   objective=safe["objective"], total_budget=safe["total_budget"], io_count=len(safe["ios"]),
                   line_item_count=len(safe["line_items"]), brief=safe)

    def to_row(self, created_at: str) -> dict:
        return {"run_id": self.run_id, "environment_id": self.environment_id, "dataset_id": self.dataset_id,
                "advertiser": self.advertiser, "market": self.market, "currency": self.currency,
                "objective": self.objective, "total_budget": self.total_budget, "io_count": self.io_count,
                "line_item_count": self.line_item_count,
                "facts_json": json.dumps(self.brief, ensure_ascii=False, default=str), "created_at": created_at}
