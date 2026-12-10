"""Deterministic offline responder for optimization (LLM_PROVIDER=mock; decision D-032).

Same input, same output. It receives the payload the model would receive (diagnosis, envelopes, the brief's insertion
orders, the KPI view, constraints) and returns the body the model must return: insertion_orders, actions, projections,
layers.proposed, layers.justified.
"""
from __future__ import annotations

import json
import re

QUADRANT_STEP = {"Q1": 0.10, "Q3": 0.10, "Q4": -0.10, "Q2": 0.0, "not_classified": 0.0}
_WORDS = {"Q1": "protect and scale", "Q2": "fix efficiency", "Q3": "unlock delivery",
          "Q4": "rebuild or reallocate", "not_classified": "not classified"}
PACING_VALUES = ("even", "front_loaded", "back_loaded")


def _money(v: float, currency: str) -> str:
    return f"{v:,.0f} {currency}"


def _action_for(diag: dict, env: dict, step_limit: float, index: int) -> dict:
    line = diag["line_item_id"]
    quadrant = diag["quadrant"]
    if diag["tracking_break"]:
        kind, target = "fix_tracking", env["from"]
        why = "Conversions are missing while clicks hold: fix tracking first. No budget action (G-11)."
    elif quadrant == "not_classified":
        kind, target = "keep", env["from"]
        why = "Not classified (missing data or KPI). Keep the line and review the data."
    else:
        kind = {"Q1": "shift_budget", "Q3": "shift_budget", "Q4": "shift_budget", "Q2": "rotate_creative"}[quadrant]
        step = QUADRANT_STEP[quadrant]
        target = env["from"] * (1 + step)
        why = (f"{quadrant} ({_WORDS[quadrant]}). Pacing {diag['pacing_pct']}%, KPI index {diag['kpi_index']}. "
               + ("Move budget within the 20% step." if kind == "shift_budget" else
                  "Budget unchanged. Test creative and audience (efficiency is the issue)."))
    target = min(max(target, env["low"]), env["high"], env["remaining"]) if kind != "fix_tracking" else env["from"]
    target = round(target, 2)
    change = round((target - env["from"]) / env["from"] * 100, 2) if env["from"] else 0.0
    if abs(change) > step_limit:
        target = round(env["from"] * (1 + (step_limit if change > 0 else -step_limit) / 100), 2)
        change = round((target - env["from"]) / env["from"] * 100, 2) if env["from"] else 0.0
    return {"action_id": f"ACT-{index:02d}", "line_item_id": line, "action_type": kind, "quadrant": quadrant,
            "from_amount": round(env["from"], 2), "to_amount": target, "change_pct": change,
            "rationale": why, "approval_required": True}


def build_insertion_orders(payload: dict, actions: list[dict]) -> list[dict]:
    """The brief's insertion orders with the horizon budget of each line. Only lines that have an action are kept,
    so the totals equal the actions total (checked by code)."""
    by_line = {a["line_item_id"]: a for a in actions}
    horizon = payload["window"]
    orders = []
    for io in payload.get("current_insertion_orders") or []:
        lines = []
        for li in io["line_items"]:
            action = by_line.get(li["line_item_id"])
            if action is None:
                continue
            changed = abs(action["to_amount"] - action["from_amount"]) > 0.005
            lines.append({
                "line_item_id": li["line_item_id"], "name": li["name"], "channel": li["channel"],
                "platform": "DV360", "type": li["type"], "budget": round(action["to_amount"], 2),
                "status": "resized" if changed else "existing",
                "kpi": {"name": li["kpi_name"], "target": li["kpi_target"], "direction": li["kpi_direction"]},
                "frequency_cap_per_week": li.get("frequency_cap_per_week"),
                "start_date": horizon["horizon_start"], "end_date": horizon["horizon_end"], "basis": "brief"})
        if not lines:
            continue
        orders.append({
            "io_id": io["io_id"], "name": io["name"], "budget": round(sum(x["budget"] for x in lines), 2),
            "pacing": io["pacing"] if io["pacing"] in PACING_VALUES else "even",
            "status": "resized" if any(x["status"] == "resized" for x in lines) else "existing",
            "line_items": lines})
    return orders


def fit_to_remaining(actions: list[dict], remaining: float, envelopes: dict) -> None:
    """Keep the horizon total within the campaign remainder by cutting shift_budget lines only, in proportion to
    their headroom above the step floor (envelope low). Keep and fix-tracking lines do not move. If the headroom is
    too small, nothing more is cut and the code check reports BUDGET_EXCEEDED."""
    total = sum(a["to_amount"] for a in actions)
    excess = round(total - remaining, 2)
    if excess <= 0:
        return
    movers = [a for a in actions if a["action_type"] == "shift_budget"]
    headroom = {a["action_id"]: max(0.0, a["to_amount"] - envelopes[a["line_item_id"]]["low"]) for a in movers}
    total_headroom = sum(headroom.values())
    if total_headroom <= 0:
        return
    for a in movers:
        share = headroom[a["action_id"]] / total_headroom
        a["to_amount"] = round(a["to_amount"] - min(headroom[a["action_id"]], excess * share), 2)
    for a in actions:
        if a["from_amount"]:
            a["change_pct"] = round((a["to_amount"] - a["from_amount"]) / a["from_amount"] * 100, 2)

def build_body(payload: dict) -> dict:
    step_limit = payload["constraints"]["max_step_size_pct"]
    currency = payload["campaign"]["currency"]
    actions = [_action_for(d, payload["envelopes"][d["line_item_id"]], step_limit, i + 1)
               for i, d in enumerate(payload["diagnosis"]) if d["line_item_id"] in payload["envelopes"]]
    fit_to_remaining(actions, payload["campaign_remaining"], payload["envelopes"])
    horizon_total = round(sum(a["to_amount"] for a in actions), 2)
    counts = payload["counts"]
    q_text = ", ".join(f"{k} {v}" for k, v in counts.items() if v)
    orders = build_insertion_orders(payload, actions)
    objective = (payload.get("kpi_view") or {}).get("objective") or "not recognised"
    return {
        "insertion_orders": orders,
        "actions": actions,
        "projections": [{
            "projection_id": "P-01", "metric": "Revenue over the horizon, all lines", "unit": currency,
            "low": round(horizon_total * 0.9, 2), "high": round(horizon_total * 1.1, 2),
            "basis": "assumption", "assumption_ids": ["AS-01"]}],
        "layers": {
            "proposed": {
                "summary": (f"Next {payload['window']['horizon_days']} days ({objective} objective): "
                            f"{_money(horizon_total, currency)} across {len(orders)} insertion order(s) and "
                            f"{sum(len(o['line_items']) for o in orders)} line item(s). Quadrants: {q_text}."),
                "highlights": [
                    f"Horizon plan {_money(horizon_total, currency)} against the remaining "
                    f"{_money(payload['campaign_remaining'], currency)}.",
                    f"Shift budget on {sum(1 for a in actions if a['action_type'] == 'shift_budget')} line(s), each within the 20% step.",
                    f"Fix tracking on {sum(1 for a in actions if a['action_type'] == 'fix_tracking')} line(s) before any budget move.",
                    "Every action needs human approval. The engine does not apply changes.",
                ],
                "changes": [{"ref": a["action_id"], "description": f"{a['action_type']} {a['line_item_id']}: "
                                                                  f"{a['from_amount']:,.2f} to {a['to_amount']:,.2f} "
                                                                  f"({a['change_pct']:+.2f}%)"} for a in actions],
            },
            "justified": {
                "reasoning": [
                    "O-01 and A-99 give the campaign budget and what remains. The horizon plan stays inside it.",
                    "A-*a gives pacing % per line; A-*b gives the KPI index over the last three days (brief rule).",
                    "The quadrant follows the glossary: pace in 90 to 110% and KPI index at least 0.95 is Q1.",
                    "Step size is capped at 20% per change (G-10). Lines with a tracking break get no budget action (G-11).",
                    "The KPI view (kpi_view rows) gives the objective's suggested metrics; the insertion orders follow the brief's structure.",
                ],
                "assumptions": [
                    {"assumption_id": "AS-01", "statement": "Projected horizon revenue is the planned amount plus or minus 10%. This is a planning band, not a forecast model.",
                     "basis": "optimization_svc/services/mock_responder.py band", "confidence": "low"},
                    {"assumption_id": "AS-02", "statement": "Recent run rate (revenue per day in the window) continues for the horizon.",
                     "basis": "analysis window", "confidence": "medium"},
                ],
                "confidence": "medium",
                "risks": ["Three days of KPI data is a short read; creative fatigue can change the index fast.",
                          "Verification data (IVT, brand safety) may be missing from the folder, so those guardrails may not be evaluated."],
                "what_would_change_the_answer": ["A longer analysis window.", "Verification data (file 11).",
                                                 "A change in the flight budget or end date."],
            },
        },
    }


def _parse_change(message: str) -> tuple[str, float] | None:
    text = message.lower()
    match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
    if not match:
        return None
    pct = float(match.group(1))
    if re.search(r"\b(reduce|cut|lower|decrease|less)\b", text):
        return "down", pct
    if re.search(r"\b(increase|raise|boost|more|add)\b", text):
        return "up", pct
    return None


def respond_chat(payload: dict) -> dict:
    change = _parse_change(payload["user_message"])
    current = payload["current_plan"]
    if change:
        direction, pct = change
        limit = payload["constraints"]["max_step_size_pct"]
        pct = min(pct, limit)
        factor = 1 + (pct / 100 if direction == "up" else -pct / 100)
        body = build_body(payload)
        for action in body["actions"]:
            if action["action_type"] == "shift_budget":
                to = round(action["from_amount"] * (1 + (QUADRANT_STEP[action["quadrant"]]) + (factor - 1)), 2)
                env = payload["envelopes"][action["line_item_id"]]
                to = min(max(to, env["low"]), env["high"], env["remaining"])
                action["to_amount"] = round(to, 2)
                action["change_pct"] = round((to - action["from_amount"]) / action["from_amount"] * 100, 2) \
                    if action["from_amount"] else 0.0
                action["rationale"] += f" Planner asked to {direction} by {pct:g}%, capped at the step limit."
        fit_to_remaining(body["actions"], payload["campaign_remaining"], payload["envelopes"])
        orders = build_insertion_orders(payload, body["actions"])
        return {
            "reply": (f"Applied a {direction} of {pct:g}% on the budget-moving lines, within the step limit. "
                      f"Every line stays inside its envelope and the campaign remainder. The insertion orders "
                      f"and line items were rebuilt from the new budgets."),
            "layers": {"observed": ["O-01 and A-99 (budget remaining) are unchanged."],
                       "analysed": ["Envelope bounds (A-*c) were applied to each line."],
                       "proposed": [f"Planner-requested {direction} {pct:g}%."],
                       "justified": ["The request is capped at 20% per change (G-10), so the plan stays auditable."]},
            "regenerate_plan": True,
            "plan": {"insertion_orders": orders, "actions": body["actions"], "projections": body["projections"],
                     "layers": body["layers"]},
        }
    return {
        "reply": (f"Current proposal: {current['summary']} The tracking, pacing and KPI logic is in the "
                  f"analysed layer. Ask for a change in percent (for example 'reduce shift by 5%') to regenerate."),
        "layers": {"observed": ["O-01 and the campaign folder files."],
                   "analysed": ["Pacing %, KPI index and quadrant per line (see the analysed layer)."],
                   "proposed": [current["summary"]],
                   "justified": current["justified"]["reasoning"][:3]},
        "regenerate_plan": False,
        "plan": None,
    }


def respond(payload: dict) -> str:
    if payload.get("task") == "optimization_plan":
        return json.dumps(build_body(payload), ensure_ascii=False)
    if payload.get("task") == "optimization_chat":
        answer = respond_chat(payload)
        return json.dumps(answer, ensure_ascii=False)
    raise ValueError("unknown task")
