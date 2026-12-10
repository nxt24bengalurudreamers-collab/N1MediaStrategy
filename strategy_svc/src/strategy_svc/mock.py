"""Deterministic offline responder for strategy (LLM_PROVIDER=mock; decision D-032).

It receives the same payload the real model receives, and returns the same JSON shape the real model must return.
The numbers come from the payload only. Same input gives the same output.
"""
from __future__ import annotations

import re

CHANNELS = ("social", "programmatic", "search")
_CHANNEL_WORDS = {
    "social": ("social", "meta", "facebook", "instagram", "tiktok"),
    "programmatic": ("programmatic", "display", "video", "ctv", "youtube", "dv360"),
    "search": ("search", "sem", "google", "brand"),
}


def _r2(value: float) -> float:
    return round(value + 1e-9, 2)


def _money(value: float, currency: str) -> str:
    return f"{value:,.0f} {currency}"


def allocate(total: float, shares: dict[str, float]) -> dict[str, float]:
    amounts = {c: _r2(total * shares[c] / 100.0) for c in CHANNELS if shares.get(c, 0) > 0}
    lead = max(amounts, key=amounts.get)
    amounts[lead] = _r2(amounts[lead] + (total - sum(amounts.values())))
    return amounts


def build_plan(payload: dict, shares: dict[str, float] | None = None) -> dict:
    campaign, budget, priors = payload["campaign"], payload["budget"], payload["priors"]
    total, currency = budget["total"], budget["currency"]
    objective = campaign["objective"]
    prior = priors["objectives"][objective]
    shares = dict(shares or {c: prior[c] for c in CHANNELS})
    shares = {c: float(shares.get(c, 0)) for c in CHANNELS}
    amounts = allocate(total, shares)
    lead = max(amounts, key=amounts.get)
    start, end = campaign["flight_start"], campaign["flight_end"]

    # Existing lines: resize each channel group to its amount, keeping the brief's ids.
    line_items_out: dict[str, list[dict]] = {}
    scale_factors: dict[str, float] = {}
    for channel in CHANNELS:
        existing = [li for li in payload["line_items"] if li["channel"] == channel]
        if not existing or channel not in amounts:
            continue
        existing_total = sum(li["budget"] for li in existing)
        scale = amounts[channel] / existing_total if existing_total else 0
        scale_factors[channel] = scale
        resized = [_r2(li["budget"] * scale) for li in existing]
        resized[-1] = _r2(resized[-1] + (amounts[channel] - sum(resized)))
        out = []
        for li, new_budget in zip(existing, resized):
            out.append({
                "line_item_id": li["line_item_id"], "name": li["name"], "channel": channel,
                "platform": "DV360", "type": li["type"], "budget": new_budget,
                "status": "existing" if abs(scale - 1) < 1e-9 else "resized",
                "kpi": {"name": li["kpi"]["name"], "target": li["kpi"]["target"],
                        "direction": li["kpi"]["direction"]},
                "frequency_cap_per_week": li.get("frequency_cap_per_week"),
                "start_date": start, "end_date": end, "basis": "brief",
            })
        line_items_out[channel] = out

    # New channels: one proposed line each, in a proposed insertion order.
    proposed_ios: list[dict] = []
    for channel in CHANNELS:
        if channel in line_items_out or amounts.get(channel, 0) <= 0 or channel == "programmatic":
            continue
        template = priors["proposed_line_items"][channel]
        proposed = {
            "line_item_id": f"PROP-{channel.upper()}-01", "name": f"{campaign['campaign_name']}_{channel.title()}_01",
            "channel": channel, "platform": template["platform"], "type": template["type"],
            "budget": amounts[channel], "status": "proposed",
            "kpi": {"name": template["kpi"]["name"], "target": template["kpi"]["target"],
                    "direction": template["kpi"]["direction"]},
            "frequency_cap_per_week": template.get("frequency_cap_per_week"),
            "start_date": start, "end_date": end, "basis": "assumption",
        }
        proposed_ios.append({"io_id": f"PROP-IO-{channel.upper()}", "name": template["io_name"],
                             "budget": amounts[channel], "pacing": "even", "status": "proposed",
                             "line_items": [proposed]})

    insertion_orders: list[dict] = []
    for io in payload["ios"]:
        lines = [li for channel in CHANNELS for li in line_items_out.get(channel, []) if li["line_item_id"] in
                 {x["line_item_id"] for x in payload["line_items"] if x["io_id"] == io["io_id"]}]
        if not lines:
            continue
        status = "resized" if any(li["status"] == "resized" for li in lines) else "existing"
        insertion_orders.append({"io_id": io["io_id"], "name": io["name"], "budget": _r2(sum(li["budget"] for li in lines)),
                                 "pacing": io.get("pacing", "even"), "status": status, "line_items": lines})
    insertion_orders.extend(proposed_ios)

    shares_out = {c: _r2(amounts[c] / total * 100) for c in amounts}
    drift = _r2(100 - sum(shares_out.values()))
    shares_out[lead] = _r2(shares_out[lead] + drift)

    proposed_by_channel = {p["line_items"][0]["channel"]: p["line_items"][0] for p in proposed_ios}
    channel_split = []
    for channel in CHANNELS:
        if channel not in amounts:
            continue
        if channel == lead:
            role = "lead"
        else:
            role = "support"
        if channel == "programmatic":
            why = (f"Prior share {shares[channel]:g}% for {objective}. Keeps the brief's "
                   f"{len(line_items_out.get('programmatic', []))} DV360 lines, resized by "
                   f"{scale_factors.get('programmatic', 1):.2f}.")
        else:
            line = proposed_by_channel.get(channel)
            why = (f"Prior share {shares[channel]:g}% for {objective}. Adds a new {channel} line, "
                   f"{line['kpi']['name']} target {line['kpi']['target']:g} (assumption, AS-02).") if line else \
                  f"Prior share {shares[channel]:g}% for {objective}."
        channel_split.append({"channel": channel, "share_pct": shares_out[channel], "amount": amounts[channel],
                              "role": role, "rationale": why})

    rates = priors["projection_rates"]
    projections = []
    prog = amounts.get("programmatic", 0)
    if prog:
        projections.append({"projection_id": "P-01", "metric": "Impressions, programmatic", "unit": "impressions",
                            "low": _r2(prog / rates["programmatic_cpm"]["high"] * 1000),
                            "high": _r2(prog / rates["programmatic_cpm"]["low"] * 1000),
                            "basis": "assumption", "assumption_ids": ["AS-03"]})
    if amounts.get("social"):
        projections.append({"projection_id": "P-02", "metric": "Impressions, social", "unit": "impressions",
                            "low": _r2(amounts["social"] / rates["social_cpm"]["high"] * 1000),
                            "high": _r2(amounts["social"] / rates["social_cpm"]["low"] * 1000),
                            "basis": "assumption", "assumption_ids": ["AS-03"]})
    if amounts.get("search"):
        projections.append({"projection_id": "P-03", "metric": "Clicks, search", "unit": "clicks",
                            "low": _r2(amounts["search"] / rates["search_cpc"]["high"]),
                            "high": _r2(amounts["search"] / rates["search_cpc"]["low"]),
                            "basis": "assumption", "assumption_ids": ["AS-03"]})

    highlights = [f"Allocated {_money(sum(amounts.values()), currency)} of {_money(total, currency)}; "
                  f"nothing left unallocated."]
    for entry in channel_split:
        highlights.append(f"{entry['channel'].title()} {entry['share_pct']:g}% = "
                          f"{_money(entry['amount'], currency)} ({entry['role']}).")
    highlights = highlights[:5]

    return {
        "channel_split": channel_split,
        "insertion_orders": insertion_orders,
        "projections": projections,
        "layers": {
            "proposed": {
                "summary": (f"Split {_money(total, currency)} for a {objective} campaign as "
                            + ", ".join(f"{e['channel']} {e['share_pct']:g}%" for e in channel_split)
                            + ". Programmatic keeps the brief's lines; social and search are proposed new lines."),
                "highlights": highlights,
                "changes": [{"ref": f"channel_split:{e['channel']}",
                             "description": f"{e['channel']} amount {_money(e['amount'], currency)} ({e['share_pct']:g}%)"}
                            for e in channel_split],
            },
            "justified": {
                "reasoning": [
                    "O-01 gives the total budget. A-01 and A-03 show the IO and line budgets reconcile to it, so it is the base.",
                    f"A-05 gives the {objective} prior shares. The split starts from them and keeps the total fixed.",
                    "A-07 is the scale factor that resizes the brief's programmatic lines to the programmatic amount.",
                    "Social and search have no lines in the brief, so one proposed line each is added (basis assumption).",
                    "Projections use the assumed rate ranges (AS-03). They are not observed performance.",
                ],
                "assumptions": [
                    {"assumption_id": "AS-01", "statement": "Channel shares follow the objective priors in channel_mix_priors.json. These are demo assumptions, not the SME playbook.",
                     "basis": "strategy_svc/config/channel_mix_priors.json", "confidence": "low"},
                    {"assumption_id": "AS-02", "statement": "Social and search KPI targets (CPM and CPA) are placeholders until an SME confirms them.",
                     "basis": "channel_mix_priors.json proposed_line_items", "confidence": "low"},
                    {"assumption_id": "AS-03", "statement": "Projected impressions and clicks use the assumed rate ranges.",
                     "basis": "channel_mix_priors.json projection_rates", "confidence": "low"},
                ],
                "confidence": "medium",
                "risks": ["New channel targets are not yet agreed with the client.",
                          "Guardrails that need verification data (IVT, brand safety) cannot be evaluated at strategy stage."],
                "what_would_change_the_answer": ["An SME playbook split for this objective and market.",
                                                 "A client priority on one channel.",
                                                 "Actual CPM or CPA history for this advertiser."],
            },
        },
        "_shares": shares_out,
    }


def _parse_shift(message: str) -> tuple[str, str, float] | None:
    text = message.lower()
    amount = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|points?|pts?|percent)?", text)
    if not amount:
        return None
    points = float(amount.group(1))
    found = []
    for channel, words in _CHANNEL_WORDS.items():
        for word in words:
            pos = text.find(word)
            if pos >= 0:
                found.append((pos, channel))
    found.sort()
    channels = []
    for _, channel in found:
        if channel not in channels:
            channels.append(channel)
    match = re.search(r"from\s+(\w+)\s+to\s+(\w+)", text)
    if match:
        src = next((c for c, w in _CHANNEL_WORDS.items() if match.group(1) in w), None)
        dst = next((c for c, w in _CHANNEL_WORDS.items() if match.group(2) in w), None)
        if src and dst and src != dst:
            return src, dst, points
    if len(channels) >= 2 and any(w in text for w in ("shift", "move", "reallocate", "from")):
        return channels[0], channels[1], points
    return None


def respond_chat(payload: dict) -> dict:
    message = payload["user_message"]
    current = payload["current_plan"]
    currency = payload["budget"]["currency"]
    shares = payload["current_shares"]
    shift = _parse_shift(message)
    observed_ids = [i["id"] for i in payload["observed"]][:6]
    if shift:
        src, dst, points = shift
        if points > 0 and shares.get(src, 0) - points >= 0:
            new_shares = dict(shares)
            new_shares[src] = round(shares[src] - points, 2)
            new_shares[dst] = round(shares.get(dst, 0) + points, 2)
            plan = build_plan(payload, new_shares)
            plan.pop("_shares", None)
            reply = (f"Moved {points:g} points from {src} to {dst}. {src.title()} goes from {shares[src]:g}% to "
                     f"{new_shares[src]:g}% and {dst} from {shares.get(dst, 0):g}% to {new_shares[dst]:g}%. "
                     f"The total stays {_money(payload['budget']['total'], currency)}.")
            return {
                "reply": reply,
                "layers": {
                    "observed": [f"{i} is the budget and brief facts used as the base." for i in observed_ids[:2]],
                    "analysed": [f"A-06: the new channel amounts are the total times the new shares."],
                    "proposed": [f"Shift {points:g} points from {src} to {dst}."],
                    "justified": ["The request keeps the total fixed and all lines inside the flight dates."],
                },
                "regenerate_plan": True,
                "plan": plan,
            }
    answer_lines = [f"{e['channel'].title()}: {e['share_pct']:g}% = {_money(e['amount'], currency)} ({e['role']})."
                    for e in current["channel_split"]]
    reasons = current["justified"]["reasoning"]
    reply = "Current split: " + " ".join(answer_lines) + " " + (reasons[1] if len(reasons) > 1 else "")
    return {
        "reply": reply,
        "layers": {
            "observed": [f"{i} (see the observed layer)" for i in observed_ids[:3]],
            "analysed": ["A-05 and A-06 give the prior shares and the amounts they produce."],
            "proposed": [current["summary"]],
            "justified": reasons[:3],
        },
        "regenerate_plan": False,
        "plan": None,
    }


def body_only(plan: dict) -> dict:
    """The part of a plan the model returns. Code adds the envelope (campaign, budget, kpi, guardrails, meta)."""
    return {
        "channel_split": plan["channel_split"],
        "insertion_orders": plan["insertion_orders"],
        "projections": plan["projections"],
        "layers": {"proposed": plan["layers"]["proposed"], "justified": plan["layers"]["justified"]},
    }


def respond(payload: dict) -> str:
    import json
    if payload.get("task") == "strategy_plan":
        return json.dumps(body_only(build_plan(payload)), ensure_ascii=False)
    if payload.get("task") == "strategy_chat":
        answer = respond_chat(payload)
        if answer.get("plan") is not None:
            answer["plan"] = body_only(answer["plan"])
        return json.dumps(answer, ensure_ascii=False)
    raise ValueError("unknown task")
