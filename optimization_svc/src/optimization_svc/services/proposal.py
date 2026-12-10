"""Optimization v1 output: the model body, its checks, and the plan document code assembles around it
(doc/data/optimization_v1_pipeline.md sections 7 and 8; four-layer rule I-18).

The model returns four blocks: analysis_summary (narrative of the analysis to date), verdict (very_necessary,
can_optimize or no_need), reasoning (5 to 10 data-backed lines with playbook and memory references) and proposal
(new remaining budget per line item, settings changes, dimension actions). Code computes every number: baselines,
the rescale to the remaining budget, the new flight budgets, the insertion-order totals, the stage split and the
observed and analysed layers. The model never changes the total budget or the money already spent.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import new_id, now_iso
from platform_svc.llm import extract_json

from ..config import VERDICT_LABELS, VERDICTS, OptimizationConfig

SCHEMA_VERSION = "optimization.v1"
PROMPT_VERSION = "optimization.v3"
TOLERANCE = 0.5

OUTPUT_CONTRACT = {
    "analysis_summary": {"summary_lines": ["4 to 8 lines: budget used and left, pacing, splits by stage, KPI results, "
                                           "each with the numbers from analysis_to_date"],
                         "working_well": [{"item": "line item or dimension value", "evidence": "numbers"}],
                         "not_working": [{"item": "line item or dimension value", "evidence": "numbers"}]},
    "verdict": {"level": "one of very_necessary | can_optimize | no_need", "headline": "one sentence"},
    "reasoning": {"lines": ["5 to 10 lines, each citing KPI numbers; cite playbook as 'Playbook slide N' and memory "
                            "rows by memory_id"],
                  "playbook_refs": ["Slide N: short quote or rule"], "memory_refs": ["memory_id"],
                  "assumptions": ["labelled assumption"], "confidence": "high | medium | low",
                  "risks": ["risk"], "what_would_change": ["signal that would change the answer"]},
    "proposal": {"line_items": [{"line_item_id": "an id from line_items", "new_remaining_budget": 0.0,
                                 "settings_changes": ["bid, frequency cap, creative rotation, targeting change"],
                                 "reason": "2 to 4 sentences with numbers"}],
                 "dimension_actions": [{"dimension": "geography | device | creative", "value": "pivot value",
                                        "change": "bid adjustment, exclusion, rotation weight", "evidence": "numbers"}]},
    "projections": [{"metric": "name", "value": "projected value", "basis": "assumption"}],
}


def _num(value) -> float | None:
    try:
        return float(str(value).replace(",", "")) if value not in (None, "") else None
    except ValueError:
        return None


def _lines(value) -> list[str]:
    if isinstance(value, str):
        value = [v for v in value.split("\n")]
    return [str(v).strip() for v in (value or []) if str(v).strip()]


def body_errors(body: dict, known_lines: set[str], cfg: OptimizationConfig, remaining: float | None = None,
                baseline: dict[str, float] | None = None, failing: set[str] | None = None) -> list[str]:
    """Contract errors. With remaining set (strict mode, first answer), the line amounts must also cover every line
    item and add to the remaining budget within OPTIMIZATION_RESCALE_WARN_PCT; a lenient second pass lets code
    rescale instead."""
    errors = []
    for key in ("analysis_summary", "verdict", "reasoning", "proposal"):
        if not isinstance(body.get(key), dict):
            errors.append(f"{key} is missing or not an object")
    if errors:
        return errors
    level = str(body["verdict"].get("level", "")).strip().lower()
    if level not in VERDICTS:
        errors.append(f"verdict.level must be one of {', '.join(VERDICTS)}")
    if not str(body["verdict"].get("headline", "")).strip():
        errors.append("verdict.headline is empty")
    if len(_lines(body["analysis_summary"].get("summary_lines"))) < 2:
        errors.append("analysis_summary.summary_lines needs at least 2 lines")
    if len(_lines(body["reasoning"].get("lines"))) < max(cfg.reasoning_min_lines - 2, 3):
        errors.append(f"reasoning.lines needs {cfg.reasoning_min_lines} to {cfg.reasoning_max_lines} lines")
    items = body["proposal"].get("line_items")
    if not isinstance(items, list) or not items:
        errors.append("proposal.line_items must list every line item with its new_remaining_budget")
        return errors
    for li in items:
        lid = str(li.get("line_item_id", "")).strip()
        if lid not in known_lines:
            errors.append(f"proposal line item {lid or '(blank)'} is not in the brief")
        amount = _num(li.get("new_remaining_budget"))
        if amount is None or amount < 0:
            errors.append(f"proposal line item {lid}: new_remaining_budget must be a number >= 0")
    if remaining is not None and not errors:
        missing = known_lines - {str(li.get("line_item_id", "")).strip() for li in items}
        if missing:
            errors.append(f"proposal.line_items must include every line item; missing {', '.join(sorted(missing))}")
        total = sum(_num(li.get("new_remaining_budget")) or 0.0 for li in items)
        if remaining and abs(total - remaining) / remaining * 100 > cfg.rescale_warn_pct:
            errors.append(f"new_remaining_budget values add to {total:,.2f} but must add to the remaining budget "
                          f"{remaining:,.2f}; start from baseline_allocation and move money between lines")
        # Consistency (governance): the proposal must match the verdict and fix a failing guardrail.
        amounts = {str(li.get("line_item_id", "")).strip(): _num(li.get("new_remaining_budget")) or 0.0 for li in items}
        changes = {str(li.get("line_item_id", "")).strip(): _lines(li.get("settings_changes")) for li in items}
        if baseline:
            moved = sum(abs(amounts.get(k, v) - v) for k, v in baseline.items()) / 2
            touched = moved > max(remaining * 0.005, 1) or any(changes.values()) \
                or bool(body["proposal"].get("dimension_actions"))
            if level in ("very_necessary", "can_optimize") and not touched:
                errors.append(f"verdict is {level} but the proposal changes nothing: move budget, add settings_changes "
                              f"or dimension_actions, or use no_need")
            for lid in sorted(failing or ()):
                cut = amounts.get(lid, baseline.get(lid, 0)) < baseline.get(lid, 0) - 0.5
                if not cut and not changes.get(lid):
                    errors.append(f"line item {lid} fails a guardrail: reduce its budget or add a settings_changes "
                                  f"entry that fixes the guardrail")
    return errors


def parse_body(text: str, known_lines: set[str], cfg: OptimizationConfig, remaining: float | None = None,
               baseline: dict[str, float] | None = None, failing: set[str] | None = None
               ) -> tuple[dict | None, list[str]]:
    try:
        body = extract_json(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, [f"output is not a JSON object: {exc}"]
    errors = body_errors(body, known_lines, cfg, remaining, baseline, failing)
    return (body, []) if not errors else (None, errors)


def strict_context(analysis: dict) -> tuple[dict[str, float], set[str]]:
    """Baseline remaining per line item and the line items that fail a guardrail (for the strict checks)."""
    baseline = {l["line_item_id"]: float(l["remaining_budget"] or 0.0) for l in analysis["line_items"]}
    failing = {l["line_item_id"] for l in analysis["line_items"]
               if (l.get("viewability_guardrail") or {}).get("status") == "fail"}
    return baseline, failing


def body_from_plan(plan: dict) -> dict:
    """The model-body view of a saved plan (used to carry blocks over when a chat answer leaves them out)."""
    return {"analysis_summary": plan["analysis_summary"],
            "verdict": {"level": plan["verdict"]["level"], "headline": plan["verdict"]["headline"]},
            "reasoning": {k: plan["reasoning"][k] for k in ("lines", "playbook_refs", "memory_refs", "assumptions",
                                                             "confidence", "risks", "what_would_change")},
            "proposal": {"line_items": [{"line_item_id": li["line_item_id"], "new_remaining_budget": li["new_remaining"],
                                         "settings_changes": li["settings_changes"], "reason": li["reason"]}
                                        for io in plan["proposal"]["insertion_orders"] for li in io["line_items"]],
                         "dimension_actions": plan["proposal"]["dimension_actions"]},
            "projections": plan.get("projections", [])}


def _allocate(remaining: float, raw: dict[str, float], baseline: dict[str, float]) -> tuple[dict[str, float], float]:
    """Scale the model amounts so they add to the remaining budget exactly (cents). Returns (amounts, scale)."""
    total = sum(raw.values())
    if total <= 0:
        raw, total = dict(baseline), sum(baseline.values())
    if total <= 0:
        return {k: 0.0 for k in raw}, 1.0
    scale = remaining / total
    out = {k: round(v * scale, 2) for k, v in raw.items()}
    residual = round(remaining - sum(out.values()), 2)
    if out and residual:
        biggest = max(out, key=out.get)
        out[biggest] = round(out[biggest] + residual, 2)
    return out, scale


def assemble(body: dict, ref: dict, provider: dict, run_id: str, cfg: OptimizationConfig, settings,
             defaults: dict[str, float] | None = None) -> tuple[dict, list[str]]:
    """The plan document for one version, and warnings. defaults: the amount kept for a line the model left out
    (chat: the current version's amount; first answer: the baseline remaining budget)."""
    analysis = ref["analysis"]
    camp = analysis["campaign"]
    warnings: list[str] = []
    lines = analysis["line_items"]
    remaining = round(max(camp["budget"] - camp["spend_to_date"], 0.0), 2)
    baseline = {l["line_item_id"]: float(l["remaining_budget"] or 0.0) for l in lines}
    proposed = {str(li["line_item_id"]).strip(): li for li in body["proposal"]["line_items"]}
    raw = {}
    for l in lines:
        item = proposed.get(l["line_item_id"])
        if item is None:
            kept = (defaults or baseline).get(l["line_item_id"], baseline[l["line_item_id"]])
            warnings.append(f"the model left out {l['name']}; {'its current' if defaults else 'its baseline'} "
                            f"remaining budget {kept:,.2f} is kept")
            raw[l["line_item_id"]] = kept
        else:
            raw[l["line_item_id"]] = float(_num(item.get("new_remaining_budget")) or 0.0)
    amounts, scale = _allocate(remaining, raw, baseline)
    if abs(scale - 1) * 100 > cfg.rescale_warn_pct:
        warnings.append(f"the model allocated {sum(raw.values()):,.2f} of {remaining:,.2f} remaining; code rescaled "
                        f"every line by {scale:.4f} so the plan stays exactly within budget")
    level = str(body["verdict"]["level"]).strip().lower()

    ios = []
    for io in analysis["insertion_orders"]:
        io_lines = []
        for l in [x for x in lines if x["io_id"] == io["io_id"]]:
            lid = l["line_item_id"]
            new = amounts[lid]
            base = baseline[lid]
            change = round((new - base) / base * 100, 2) if base else (0.0 if not new else 100.0)
            if abs(change) > settings.max_step_size_pct:
                warnings.append(f"{l['name']}: remaining budget changes {change:+.1f}%, above the "
                                f"{settings.max_step_size_pct:g}% step guideline; review before approval")
            item = proposed.get(lid, {})
            io_lines.append({
                "line_item_id": lid, "name": l["name"], "type": l["type"], "stage": l["stage"],
                "kpi": l["kpi"], "pacing_pct": l["pacing_pct"],
                "original_budget": l["budget"], "spend_to_date": l["spend_to_date"],
                "baseline_remaining": round(base, 2), "new_remaining": new,
                "new_total_budget": round(l["spend_to_date"] + new, 2), "change_pct": change,
                "share_of_remaining_pct": round(new / remaining * 100, 2) if remaining else 0.0,
                "settings_changes": _lines(item.get("settings_changes")),
                "reason": str(item.get("reason") or "").strip() or "No change proposed; baseline kept.",
            })
        base_io = round(sum(x["baseline_remaining"] for x in io_lines), 2)
        new_io = round(sum(x["new_remaining"] for x in io_lines), 2)
        ios.append({"io_id": io["io_id"], "name": io["name"], "stage": io["stage"],
                    "original_budget": io["budget"], "spend_to_date": io["spend_to_date"],
                    "baseline_remaining": base_io, "new_remaining": new_io,
                    "new_total_budget": round(io["spend_to_date"] + new_io, 2),
                    "change_pct": round((new_io - base_io) / base_io * 100, 2) if base_io else 0.0,
                    "line_items": io_lines})
    moved = sum(abs(x["new_remaining"] - x["baseline_remaining"]) for io in ios for x in io["line_items"]) / 2
    if level == "no_need" and moved > max(remaining * 0.01, 1):
        warnings.append(f"verdict is no_need but {moved:,.2f} moves between line items")
    any_settings = any(li["settings_changes"] for io in ios for li in io["line_items"])
    if level != "no_need" and moved <= max(remaining * 0.005, 1) and not any_settings \
            and not body["proposal"].get("dimension_actions"):
        warnings.append(f"verdict is {level} but the proposal changes no budget, setting or dimension")
    if level != analysis["code_signal"]:
        warnings.append(f"model verdict {level} differs from the code signal {analysis['code_signal']}; "
                        f"read the reasoning before approval")
    stage_split = []
    for stage in dict.fromkeys(io["stage"] for io in ios):
        b = sum(io["baseline_remaining"] for io in ios if io["stage"] == stage)
        n = sum(io["new_remaining"] for io in ios if io["stage"] == stage)
        stage_split.append({"stage": stage, "baseline_remaining": round(b, 2), "new_remaining": round(n, 2),
                            "baseline_share_pct": round(b / remaining * 100, 2) if remaining else 0.0,
                            "new_share_pct": round(n / remaining * 100, 2) if remaining else 0.0})
    reasoning_lines = _lines(body["reasoning"].get("lines"))
    if not cfg.reasoning_min_lines <= len(reasoning_lines) <= cfg.reasoning_max_lines:
        warnings.append(f"reasoning has {len(reasoning_lines)} lines (expected {cfg.reasoning_min_lines} to "
                        f"{cfg.reasoning_max_lines})")
    memory_ids = {r["memory_id"] for r in ref["memory"]["rows"]}
    memory_refs = [m for m in _lines(body["reasoning"].get("memory_refs"))]
    unknown_refs = [m for m in memory_refs if m not in memory_ids]
    if unknown_refs:
        warnings.append(f"reasoning cites memory rows that were not supplied: {', '.join(unknown_refs[:5])}")
    if not memory_refs and memory_ids:
        warnings.append("reasoning cites no historical memory row")
    if not _lines(body["reasoning"].get("playbook_refs")):
        warnings.append("reasoning cites no playbook rule")
    allocated_total = round(camp["spend_to_date"] + sum(io["new_remaining"] for io in ios), 2)
    summary = body["analysis_summary"]
    verdict = {"level": level, "label": VERDICT_LABELS[level], "headline": str(body["verdict"]["headline"]).strip(),
               "code_signal": analysis["code_signal"], "agrees_with_code": level == analysis["code_signal"]}
    reasoning = {"lines": reasoning_lines, "playbook_refs": _lines(body["reasoning"].get("playbook_refs")),
                 "memory_refs": memory_refs, "assumptions": _lines(body["reasoning"].get("assumptions")),
                 "confidence": str(body["reasoning"].get("confidence") or "medium").lower(),
                 "risks": _lines(body["reasoning"].get("risks")),
                 "what_would_change": _lines(body["reasoning"].get("what_would_change"))}
    dimension_actions = [{"dimension": str(d.get("dimension", "")).lower(), "value": str(d.get("value", "")),
                          "change": str(d.get("change", "")), "evidence": str(d.get("evidence", ""))}
                         for d in body["proposal"].get("dimension_actions") or [] if isinstance(d, dict)]
    highlights = [f"Verdict: {verdict['label']}. {verdict['headline']}"]
    for io in ios:
        highlights.append(f"{io['name']}: remaining {io['baseline_remaining']:,.0f} -> {io['new_remaining']:,.0f} "
                          f"{ref['campaign']['currency']} ({io['change_pct']:+.1f}%)")
    highlights.append(f"Spent {camp['spend_to_date']:,.0f} of {camp['budget']:,.0f}; {remaining:,.0f} re-allocated "
                      f"over {analysis['as_of']['days_remaining']} days")
    plan = {
        "schema_version": SCHEMA_VERSION,
        "use_case": "optimization",
        "plan_meta": {"plan_id": new_id("pln"), "run_id": run_id, "version": 1, "parent_version": None,
                      "change_request": None, "created_at": now_iso(),
                      "provider": {**provider, "prompt_version": PROMPT_VERSION},
                      "source_upload": ref["source_upload"]},
        "campaign": ref["campaign"],
        "budget": {"total": camp["budget"], "currency": ref["campaign"]["currency"],
                   "spent_to_date": camp["spend_to_date"], "remaining": remaining,
                   "allocated": allocated_total, "unallocated": round(camp["budget"] - allocated_total, 2),
                   "within_budget": allocated_total <= camp["budget"] + TOLERANCE},
        "analysis_to_date": analysis,
        "dimension_pivots": ref["pivots"],
        "dimension_highlights": ref["highlights"],
        "analysis_summary": {"summary_lines": _lines(summary.get("summary_lines")),
                             "working_well": [w for w in summary.get("working_well") or [] if isinstance(w, dict)],
                             "not_working": [w for w in summary.get("not_working") or [] if isinstance(w, dict)]},
        "verdict": verdict,
        "reasoning": reasoning,
        "proposal": {"remaining_budget": remaining, "days_remaining": analysis["as_of"]["days_remaining"],
                     "insertion_orders": ios, "stage_split": stage_split, "dimension_actions": dimension_actions,
                     "rescale_factor": round(scale, 6)},
        "memory_used": {"basis": ref["memory"]["basis"], "rows": ref["memory"]["rows"]},
        "playbook": ref["playbook"],
        "guardrails": analysis["guardrails"],
        "projections": [p for p in body.get("projections") or [] if isinstance(p, dict)],
        "layers": {
            "observed": {"dataset": ref["dataset"], "source_files": ref["source_files"], "as_of": analysis["as_of"],
                         "brief": {"total_budget": camp["budget"], "insertion_orders": ref["brief_ios"],
                                   "line_items": ref["brief_lines"], "guardrails": ref["brief_guardrails"]},
                         "delivery_to_date": [{"line_item_id": l["line_item_id"], "name": l["name"],
                                               "spend": l["spend_to_date"], **l["delivery"]} for l in lines],
                         "memory_rows": [r["memory_id"] for r in ref["memory"]["rows"]],
                         "playbook": {k: ref["playbook"][k] for k in ("file", "slides", "chars")}},
            "analysed": {"campaign_pacing": {k: camp[k] for k in ("spend_to_date", "expected_spend_to_date",
                                                                   "pacing_pct", "pace_status", "remaining_budget",
                                                                   "required_daily_spend", "trailing_avg_daily_spend",
                                                                   "projected_end_pct_of_budget")},
                         "line_items": [{"line_item_id": l["line_item_id"], "name": l["name"],
                                         "pacing_pct": l["pacing_pct"], "pace_status": l["pace_status"],
                                         "kpi": l["kpi"]["name"], "kpi_index_to_date": l["kpi"]["index_to_date"],
                                         "kpi_index_trailing": l["kpi"]["index_trailing"],
                                         "kpi_status": l["kpi"]["status"]} for l in lines],
                         "stages": analysis["stages"], "guardrails": analysis["guardrails"],
                         "dimension_highlights": ref["highlights"], "code_signal": analysis["code_signal"]},
            "proposed": {"summary": verdict["headline"], "verdict": verdict["level"], "highlights": highlights[:5],
                         "allocation": [{"io_id": io["io_id"], "name": io["name"],
                                         "new_remaining": io["new_remaining"], "new_total_budget": io["new_total_budget"]}
                                        for io in ios],
                         "dimension_actions": dimension_actions,
                         "constraints": [f"total budget {camp['budget']:,.2f} unchanged",
                                         f"spend to date {camp['spend_to_date']:,.2f} fixed",
                                         f"new remaining allocations add to {remaining:,.2f}",
                                         "no change is pushed to DV360 without human approval"]},
            "justified": {"why": reasoning_lines, "playbook_refs": reasoning["playbook_refs"],
                          "memory_refs": memory_refs, "assumptions": reasoning["assumptions"],
                          "confidence": reasoning["confidence"], "risks": reasoning["risks"],
                          "what_would_change": reasoning["what_would_change"]},
        },
        "validation": {"schema_valid": True, "budget_check": False, "grounding_check": True, "warnings": [],
                       "checked_by": "code"},
    }
    return plan, warnings


def checks(plan: dict) -> tuple[tuple[str, str] | None, list[str]]:
    """Blocking failure (code, message) or None, and warnings. Totals must add up exactly (within 0.5)."""
    budget = plan["budget"]
    blocking = None
    if not budget["within_budget"]:
        blocking = ("BUDGET_EXCEEDED", f"plan adds to {budget['allocated']:,.2f} against {budget['total']:,.2f}")
    prop = plan["proposal"]
    new_sum = round(sum(io["new_remaining"] for io in prop["insertion_orders"]), 2)
    if abs(new_sum - prop["remaining_budget"]) > TOLERANCE:
        blocking = blocking or ("BUDGET_EXCEEDED", f"new allocations {new_sum:,.2f} differ from the remaining budget "
                                                   f"{prop['remaining_budget']:,.2f}")
    for io in prop["insertion_orders"]:
        lines = round(sum(li["new_remaining"] for li in io["line_items"]), 2)
        if abs(lines - io["new_remaining"]) > TOLERANCE:
            blocking = blocking or ("BUDGET_EXCEEDED", f"{io['io_id']}: line items {lines:,.2f} differ from "
                                                       f"the order {io['new_remaining']:,.2f}")
        if any(li["new_remaining"] < 0 for li in io["line_items"]):
            blocking = blocking or ("BUDGET_EXCEEDED", f"{io['io_id']}: a negative line allocation")
    warnings = list(plan["analysis_to_date"].get("warnings", []))
    for g in plan["guardrails"]:
        if g["status"] == "fail":
            warnings.append(f"guardrail '{g['metric']}' fails on {', '.join(g['failing_line_items'])}")
    return blocking, warnings
