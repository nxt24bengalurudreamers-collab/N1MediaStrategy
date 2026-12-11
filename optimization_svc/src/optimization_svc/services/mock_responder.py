"""Deterministic offline responder for optimization v1 (LLM_PROVIDER=mock; decision D-032).

Same input, same output. It reads the payload the model would read and returns a body that follows the output
contract: the verdict follows the code signal; a line failing a guardrail gives 15% of its remaining budget, a line
with a low KPI gives 10%; the freed money goes to lines with a good KPI index, in proportion to their index.
Chat: "increase|decrease <line item words> by N%" regenerates the plan; "no change|keep" returns the baseline;
anything else is answered without a new plan.
"""
from __future__ import annotations

import json
import re


def _slide(playbook: str, words: tuple[str, ...]) -> str:
    for block in (playbook or "").split("\n\n"):
        head, _, body = block.partition("\n")
        if any(w in body.lower() for w in words):
            return f"{head.strip(':')}: {body.strip().splitlines()[0][:140]}"
    return "Slide 1: playbook guidance"


def _allocation(payload: dict, nudges: dict[str, float] | None = None) -> dict[str, float]:
    an = payload["analysis_to_date"]
    lines = an["line_items"]
    alloc = {l["line_item_id"]: float(l["remaining_budget"] or 0) for l in lines}
    if an["code_signal"] == "no_need" and not nudges:
        return alloc
    freed = 0.0
    for l in lines:
        cut = 0.0
        if (l.get("viewability_guardrail") or {}).get("status") == "fail":
            cut = 0.15
        elif l["kpi"]["status"] == "low":
            cut = 0.10
        if nudges and l["line_item_id"] in nudges:
            cut = -nudges[l["line_item_id"]]
        delta = alloc[l["line_item_id"]] * cut
        alloc[l["line_item_id"]] -= delta
        freed += delta
    receivers = [l for l in lines if l["kpi"]["status"] == "good" and not (l.get("viewability_guardrail") or {})
                 .get("status") == "fail" and not (nudges and l["line_item_id"] in nudges)]
    if not receivers:
        receivers = [l for l in lines if not (nudges and l["line_item_id"] in nudges)] or lines
    weights = {l["line_item_id"]: max(l["kpi"]["index_to_date"] or 1.0, 0.1) for l in receivers}
    total_w = sum(weights.values())
    for lid, w in weights.items():
        alloc[lid] += freed * w / total_w
    return {k: round(max(v, 0.0), 2) for k, v in alloc.items()}


def build_body(payload: dict, nudges: dict[str, float] | None = None, planner_note: str | None = None) -> dict:
    an = payload["analysis_to_date"]
    c, asof = an["campaign"], an["as_of"]
    cur = payload["campaign"].get("currency") or ""
    lines = an["line_items"]
    alloc = _allocation(payload, nudges)
    level = an["code_signal"] if not nudges else ("can_optimize" if an["code_signal"] == "no_need" else an["code_signal"])
    memory = payload["historical_memory"]["rows"]
    mem_ids = [m["memory_id"] for m in memory[:2]]
    guard_fail = [g for g in an["guardrails"] if g["status"] == "fail"]
    pb_guard = _slide(payload.get("playbook_text", ""), ("guardrail", "viewab", "brand safety"))
    pb_opt = _slide(payload.get("playbook_text", ""), ("optimi", "pacing", "reallocat"))
    summary = [
        f"Day {asof['days_elapsed']} of {asof['flight_days']}: spent {c['spend_to_date']:,.0f} of {c['budget']:,.0f} {cur} "
        f"({c['share_spent_pct']}%), {c['remaining_budget']:,.0f} {cur} left for {asof['days_remaining']} days.",
        f"Campaign pacing is {c['pacing_pct']}% of even delivery ({c['pace_status']}); trailing daily spend "
        f"{c['trailing_avg_daily_spend']:,.0f} vs required {c['required_daily_spend'] or 0:,.0f}.",
    ]
    for io in an["insertion_orders"]:
        summary.append(f"{io['name']} ({io['stage']}): {io['spend_to_date']:,.0f} of {io['budget']:,.0f} spent, "
                       f"pacing {io['pacing_pct']}%.")
    for l in lines:
        k = l["kpi"]
        summary.append(f"{l['name']}: {k['name']} {k['actual_to_date']} vs target {k['target']} "
                       f"(index {k['index_to_date']}, {k['status']}).")
    working = [{"item": w["line_item_id"], "evidence": w["fact"]} for w in an["working_well"]]
    not_working = [{"item": w["line_item_id"], "evidence": w["fact"] + " | " + ", ".join(w["issues"])}
                   for w in an["not_working"]]
    highlights = payload.get("dimension_highlights", [])
    reasoning = [f"Spend to date {c['spend_to_date']:,.0f} {cur} is {c['pacing_pct']}% of the even-pacing expectation "
                 f"{c['expected_spend_to_date']:,.0f}, so total delivery is {c['pace_status'].replace('_', ' ')}."]
    for g in guard_fail:
        reasoning.append(f"Guardrail '{g['metric']}' (minimum {g['threshold']}) fails on "
                         f"{', '.join(g['failing_line_items'])}; per {pb_guard.split(':')[0]} guardrails are fixed "
                         f"before efficiency, so that line gives 15% of its remaining budget.")
    for l in lines:
        k = l["kpi"]
        if k["status"] == "good":
            reasoning.append(f"{l['name']} beats its {k['name']} target ({k['actual_to_date']} vs {k['target']}, "
                             f"index {k['index_to_date']}) and paces at {l['pacing_pct']}%: protect and receive budget.")
        elif k["status"] == "low":
            reasoning.append(f"{l['name']} misses its {k['name']} target (index {k['index_to_date']}): reduce by 10%.")
    for h in highlights[:2]:
        reasoning.append(f"{h['dimension'].title()} '{h['value']}' is the {h['rank']} on {h['kpi']} "
                         f"({h['kpi_value']} vs file total {h['file_total']}, index {h['index_vs_total']}).")
    if mem_ids:
        reasoning.append(f"Memory {mem_ids[0]} ({memory[0]['checkpoint_label']}, {memory[0]['verdict_level']}): "
                         f"{memory[0]['action_taken'][:160]}")
    reasoning.append(f"{pb_opt.split(':')[0]} guides re-allocation toward lines with the best KPI index within the step "
                     f"guideline of {payload['constraints']['step_guideline_pct']}%.")
    if planner_note:
        reasoning.insert(0, f"Planner context applied: {planner_note[:200]}")
    reasoning = reasoning[:10]
    while len(reasoning) < 5:
        reasoning.append(f"The trailing {len(asof['trailing_days'])}-day trend is read alongside the to-date figures.")
    dim_actions = []
    for h in highlights:
        if h["rank"] == "best" and len(dim_actions) < 3:
            dim_actions.append({"dimension": h["dimension"], "value": h["value"],
                                "change": "+10% bid adjustment within the existing line items",
                                "evidence": f"{h['kpi']} index {h['index_vs_total']} vs file total"})
    items = []
    for l in lines:
        base = float(l["remaining_budget"] or 0)
        new = alloc[l["line_item_id"]]
        changes = []
        if (l.get("viewability_guardrail") or {}).get("status") == "fail":
            changes.append(f"set Active View viewability targeting to {l['viewability_guardrail']['threshold']:.0%}")
        items.append({"line_item_id": l["line_item_id"], "new_remaining_budget": new, "settings_changes": changes,
                      "reason": (f"{'+' if new > base else '-'}{abs(new - base):,.0f} "
                                 f"{cur} {'to' if new > base else 'from'} this line: "
                                 if abs(new - base) >= 0.5 else "Kept: ")
                                + f"baseline remaining {base:,.0f}, proposed {new:,.0f}. KPI index "
                                  f"{l['kpi']['index_to_date']}, pacing {l['pacing_pct']}%."})
    headline = {"very_necessary": "Fix the failing guardrail and move budget toward the strongest lines now.",
                "can_optimize": "The plan works; a measured re-allocation can lift results.",
                "no_need": "Every line is on track; keep the plan and watch the next checkpoint."}[level]
    return {
        "analysis_summary": {"summary_lines": summary[:8], "working_well": working, "not_working": not_working},
        "verdict": {"level": level, "headline": headline},
        "reasoning": {"lines": reasoning, "playbook_refs": [pb_guard, pb_opt], "memory_refs": mem_ids,
                      "assumptions": ["Assumption: KPI efficiency of receiving lines holds at higher spend."],
                      "confidence": "medium", "risks": ["Receiving lines may see CPM rise as spend scales."],
                      "what_would_change": ["A trailing KPI index drop below the good threshold on a receiving line."]},
        "proposal": {"line_items": items, "dimension_actions": dim_actions},
        "projections": [{"metric": "end-of-flight spend", "value": f"{c['budget']:,.0f} {cur}",
                         "basis": "assumption: required daily spend is delivered"}],
    }


_CHANGE = re.compile(r"\b(increase|raise|boost|decrease|reduce|cut|lower)\b\s+(.+?)\s+by\s+(\d+(?:\.\d+)?)\s*%", re.I)


def respond_chat(payload: dict) -> dict:
    message = payload["user_message"]
    lines = payload["analysis_to_date"]["line_items"]
    match = _CHANGE.search(message)
    layers = {"observed": [f"current plan version {payload['current_plan']['version']}"],
              "analysed": [], "proposed": [], "justified": []}
    if match:
        verb, words, pct = match.group(1).lower(), match.group(2).lower(), float(match.group(3)) / 100
        tokens = [t for t in re.split(r"[^a-z0-9]+", words) if len(t) > 2]
        target = next((l for l in lines if all(t in l["name"].lower() for t in tokens)), None) \
            or next((l for l in lines if any(t in l["name"].lower() for t in tokens)), None)
        if target:
            sign = 1 if verb in ("increase", "raise", "boost") else -1
            body = build_body(payload, {target["line_item_id"]: sign * pct}, planner_note=message)
            layers["proposed"] = [f"{verb} {target['name']} by {pct:.0%}, rebalanced across the other lines"]
            layers["justified"] = ["planner instruction, applied within the remaining budget"]
            return {"reply": f"Done: {target['name']} {verb}d by {pct:.0%} of its remaining budget; the other lines "
                             f"were rebalanced so the plan still adds to the remaining budget.",
                    "layers": layers, "regenerate_plan": True, "plan": body}
    if re.search(r"\b(no change|keep (the )?baseline|keep everything)\b", message, re.I):
        payload = json.loads(json.dumps(payload))
        payload["analysis_to_date"]["code_signal"] = "no_need"
        body = build_body(payload, planner_note=message)
        layers["proposed"] = ["baseline allocation kept"]
        return {"reply": "Understood: the baseline allocation is kept for the remaining days.", "layers": layers,
                "regenerate_plan": True, "plan": body}
    c = payload["analysis_to_date"]["campaign"]
    layers["analysed"] = [f"pacing {c['pacing_pct']}%", f"remaining {c['remaining_budget']:,.0f}"]
    layers["justified"] = payload["current_plan"].get("reasoning", [])[:3]
    return {"reply": (f"The current proposal is version {payload['current_plan']['version']} "
                      f"({payload['current_plan']['verdict']}). Campaign pacing is {c['pacing_pct']}% with "
                      f"{c['remaining_budget']:,.0f} left. Ask me to 'increase <line item> by N%' to change it."),
            "layers": layers, "regenerate_plan": False, "plan": None}


def respond(payload: dict) -> str:
    if payload.get("task") == "optimization_plan":
        return json.dumps(build_body(payload), ensure_ascii=False)
    if payload.get("task") == "optimization_chat":
        return json.dumps(respond_chat(payload), ensure_ascii=False)
    raise ValueError("unknown task")
