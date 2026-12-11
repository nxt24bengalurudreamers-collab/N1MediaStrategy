"""Offline responder for LLM_PROVIDER=mock (tests and demos without a key). Deterministic.

It answers the same payload a model gets: the matrix is the average of the memory campaigns with the same objective
(or the objective default), the client split is read from the brief's line items, and one brief budget cell is
changed so the refined-brief path is exercised. Line items fill the slots of the second call. Chat: "search 25, social 40, programmatic 35" regenerates the plan
with those channel totals; anything else is answered without a new version.
"""
from __future__ import annotations

import json
import re

DEFAULT = {
    "awareness": {"search": (3, 4, 3), "social": (16, 9, 3), "programmatic": (35, 19, 8)},
    "consideration": {"search": (3, 10, 7), "social": (10, 20, 7), "programmatic": (13, 20, 10)},
    "conversion": {"search": (2, 8, 28), "social": (5, 10, 17), "programmatic": (5, 9, 16)},
}
GEO = ["Top 10 metro areas by category sales", "Rest of market (national)"]
DEVICE = {"search": ["Mobile", "Desktop"], "social": ["Mobile app", "Mobile app"],
          "programmatic": ["Connected TV", "Mobile and desktop web"]}
CREATIVE = {"search": ["Responsive search ads, brand terms", "Responsive search ads, category terms"],
            "social": ["6s vertical video", "Carousel with product benefits"],
            "programmatic": ["15s and 30s video", "Rich-media display"]}


def _stage_key(objective: str) -> str:
    o = (objective or "").lower()
    return "conversion" if any(w in o for w in ("conversion", "lead", "install", "sales")) else (
        "consideration" if "consider" in o else "awareness")


def _matrix(payload: dict) -> dict:
    channels = payload["matrix_definition"]["channels"]
    stages = payload["matrix_definition"]["funnel_stages"]
    objective = str(payload["brief_profile_read_by_code"].get("objective") or "")
    same = [c["allocation_matrix_pct"] for c in payload["historical_memory"]["campaigns"]
            if str(c.get("objective", "")).lower() == objective.lower()]
    if same:
        return {ch: {st: round(sum(m.get(ch, {}).get(st, 0) for m in same) / len(same), 2) for st in stages}
                for ch in channels}
    base = DEFAULT[_stage_key(objective)]
    return {ch: {st: float(base.get(ch, (5, 5, 5))[i % 3]) for i, st in enumerate(stages)} for ch in channels}


def _client_split(text: str) -> dict:
    t = text.lower()
    search = 1 if re.search(r"\bsearch\b|google ads|\bsem\b", t) else 0
    social = 1 if re.search(r"\bsocial\b|meta|facebook|instagram|tiktok", t) else 0
    if not search and not social:
        return {"search": 0, "social": 0, "programmatic": 100,
                "basis": "Every line item in the brief is a DV360 buy (video, display, YouTube, CTV), so the client split is all programmatic."}
    share = round(100 / (1 + search + social), 2)
    return {"search": share * search, "social": share * social, "programmatic": share,
            "basis": "The brief names several channels; an equal split is assumed."}


def _budget_cell(text: str):
    """First numeric cell under a header that contains 'budget' (not the total). Returns (sheet, cell, value)."""
    sheet, header_cols = None, {}
    for line in text.splitlines():
        m = re.match(r'### Sheet "(.+)"', line)
        if m:
            sheet, header_cols = m.group(1), {}
            continue
        row = re.match(r"R(\d+): (.*)", line)
        if not row or sheet is None:
            continue
        cells = re.findall(r'([A-Z]+)(\d+)=("[^"]*"|[^|]+)', row.group(2))
        if row.group(1) == "1":
            header_cols = {col for col, _, v in cells if "budget" in v.lower() and "total" not in v.lower()}
            continue
        for col, r, v in cells:
            v = v.strip()
            if col in header_cols and re.fullmatch(r"-?\d+(\.\d+)?", v):
                return sheet, f"{col}{r}", float(v)
    return None


def _text(n: int, subject: str) -> str:
    base = [f"{subject} follows the playbook rule that every channel has one role and one KPI.",
            "The historical campaigns in this domain show this weight delivered efficient results without breaking guardrails.",
            "The audience is reachable here at a reasonable cost, and frequency stays inside the cap.",
            "The weight is large enough to pass minimum viable spend but small enough to avoid diminishing returns.",
            "Performance will be read weekly and the planner can move budget if the KPI index falls below target."]
    return " ".join(base[:n])


def _timing(payload: dict) -> dict | None:
    ml = payload.get("ml_timing_forecast") or {}
    if ml.get("status") != "ok":
        return None
    p = ml["proposed"]
    return {"decision": "shift" if p["shift_days"] else "keep", "start_date": p["recommended_start"],
            "end_date": p["recommended_end"], "shift_days": p["shift_days"], "days_of_week": p["best_days_of_week"],
            "dayparts": p["best_dayparts"], "devices": p["best_devices"], "geo_regions": p["best_geo_regions"],
            "justification": {"ml_evidence": f"The ML ensemble projects {p['projected_uplift_pct']:+.1f}% at "
                                             f"{p['recommended_start']}.",
                              "strategy_fit": "The timing follows the objective and the playbook's flighting rules.",
                              "risk": "This is a projection from synthetic history, not observed delivery."}}


def _body(payload: dict, matrix: dict) -> dict:
    channels = payload["matrix_definition"]["channels"]
    stages = payload["matrix_definition"]["funnel_stages"]
    profile = payload["brief_profile_read_by_code"]
    memory_ids = [c["campaign_id"] for c in payload["historical_memory"]["campaigns"]][:3]
    just = {f"{c}_{s}": _text(4, f"{c.title()} at the {s} stage") for c in channels for s in stages}
    just.update({f"total_{c}": _text(3, f"The {c} total") for c in channels})
    just.update({f"total_{s}": _text(3, f"The {s} total") for s in stages})
    return {
        "brief_profile": {**{k: profile.get(k) for k in ("brand", "domain", "subdomain", "objective", "market",
                                                         "currency")},
                          "total_budget": payload["total_budget"],
                          "total_budget_cell": payload["brief_profile_cells"].get("total_budget")},
        "client_split": _client_split(payload["media_brief_text"]),
        "matrix_pct": matrix,
        **({"timing_recommendation": _timing(payload)} if _timing(payload) else {}),
        "matrix_justification": just,
        "projections": [{"metric": "Blended CPM", "value": "about 8 in the brief currency",
                         "basis": "assumption: memory campaigns in the same domain"}],
        "layers": {"proposed": {"summary": "Rebalanced 3x3 plan led by the objective's lead channels.",
                                "highlights": ["Matrix follows the objective", "Two line items per insertion order",
                                               "Client budget kept unchanged"]},
                   "justified": {"reasoning": ["Offline responder: matrix from the memory average for this objective."],
                                 "assumptions": ["ASSUMPTION: memory campaigns represent this brand"],
                                 "confidence": "low", "risks": ["Offline responder, not a model"],
                                 "what_would_change": ["A live model answer"],
                                 "memory_campaigns_cited": memory_ids, "playbook_slides_cited": ["Slide 11"]}},
    }


def _line_items(payload: dict) -> list[dict]:
    lines = []
    for slot in payload["slots_to_fill"]:
        c, s = slot["io_key"].split("_", 1)
        i = slot["slot"] - 1
        lines.append({"io_key": slot["io_key"], "name": f"{c.title()} {s} {i + 1}",
                      "geography": GEO[i % 2], "device": DEVICE.get(c, ["All", "All"])[i % 2],
                      "creative": CREATIVE.get(c, ["Standard", "Standard"])[i % 2],
                      "share_of_io_pct": 60 if i == 0 else 40,
                      "kpi": {"awareness": "vCPM", "consideration": "CTR", "conversion": "CPA"}.get(s, "CPM"),
                      "justification": _text(3, f"This {c} line item")})
    return lines


def _requested_totals(message: str, channels: list[str]) -> dict:
    found = {}
    for ch in channels:
        m = re.search(rf"{ch}\D{{0,12}}?(\d+(?:\.\d+)?)", message.lower())
        if m:
            found[ch] = float(m.group(1))
    return found if len(found) == len(channels) else {}


def respond(payload: dict) -> str:
    if payload.get("task") == "strategy_plan":
        return json.dumps(_body(payload, _matrix(payload)))
    if payload.get("task") == "strategy_line_items":
        return json.dumps({"line_items": _line_items(payload)})
    if payload.get("task") == "strategy_brief_changes":
        cell = _budget_cell(payload["media_brief_text"])
        changes = [] if not cell else [{"sheet": cell[0], "cell": cell[1], "new_value": round(cell[2] * 0.9),
                                        "reasoning": {"change": f"{cell[1]} moves from {cell[2]:g} to {round(cell[2] * 0.9)}",
                                                      "why": "The plan moves part of the programmatic budget to new channels",
                                                      "evidence": "Memory campaigns in this domain used a mixed split",
                                                      "impact": "The brief's programmatic budgets now follow the plan"}}]
        return json.dumps({"cell_changes": changes})
    if payload.get("task") == "strategy_chat":
        channels = payload["matrix_definition"]["channels"]
        totals = _requested_totals(payload["user_message"], channels)
        current = payload["current_plan"]["matrix_pct"]
        if not totals:
            return json.dumps({"reply": "The current split follows the objective, the playbook and the memory "
                                        "learnings; no change was requested, so the plan stays as it is.",
                               "layers": {"observed": ["current plan matrix"], "analysed": ["no change requested"],
                                          "proposed": ["keep the current version"],
                                          "justified": ["the question did not ask for a change"]},
                               "regenerate_plan": False, "plan": None})
        matrix = {}
        for ch in channels:
            row = current[ch]
            row_sum = sum(row.values()) or 1
            matrix[ch] = {st: round(v * totals[ch] / row_sum, 2) for st, v in row.items()}
        body = _body(payload, matrix)
        body["client_split"] = payload["current_plan"]["split_journey"]["client"]
        body["layers"]["justified"]["reasoning"].append(f"The planner asked for channel totals {totals}.")
        return json.dumps({"reply": f"Done. The channel totals are now {', '.join(f'{k} {v:g}%' for k, v in totals.items())}; "
                                    "the stage mix inside each channel is kept.",
                           "layers": {"observed": ["planner request"], "analysed": ["rescaled each channel row"],
                                      "proposed": ["new version with the requested totals"],
                                      "justified": ["the planner's context overrides the earlier weights"]},
                           "regenerate_plan": True, "plan": body})
    return json.dumps({"error": "unknown task"})
