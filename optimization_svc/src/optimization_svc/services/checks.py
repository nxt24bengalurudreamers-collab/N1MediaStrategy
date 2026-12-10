"""Code checks on a plan before it is saved: grounding, tracking first, step size, budget and the insertion-order
totals (G-10, G-11; doc/data/optimization_campaign_folder_v1.md section 5).

A blocking failure saves the version as invalid and sends the run to needs_review. Warnings never block.
The first blocking failure found is reported; later ones are not listed.
"""
from __future__ import annotations

from ..models.constants import STEP_ROUNDING_PCT, TOLERANCE

NEW_LINE_PREFIX = "PROP-"


def checks(plan: dict, analysis: dict, settings, known_line_ids: list[str] | None = None
           ) -> tuple[tuple[str, str] | None, list[str], bool]:
    """Returns (blocking failure as (code, message) or None, warnings, grounding_ok).

    known_line_ids: the line item ids of the brief (the grounding source for insertion-order lines).
    """
    diagnosis = {d["line_item_id"]: d for d in analysis["diagnosis"]}
    known = set(known_line_ids or []) | set(diagnosis)
    remaining = analysis["campaign_remaining"]
    warnings: list[str] = list(analysis.get("warnings", []))
    blocking = None
    grounding_ok = True
    for action in plan["actions"]:
        diag = diagnosis.get(action["line_item_id"])
        if diag is None:
            grounding_ok = False
            blocking = blocking or ("GROUNDING_FAILED", f"action on {action['line_item_id']}, which is not in the data")
            continue
        if diag["tracking_break"] and action["action_type"] == "shift_budget":
            blocking = blocking or ("TRACKING_FIRST",
                                    f"budget move on {action['line_item_id']} while tracking is broken (G-11)")
        limit = settings.max_step_size_pct + STEP_ROUNDING_PCT
        if action["action_type"] == "shift_budget" and abs(action["change_pct"]) > limit:
            blocking = blocking or ("STEP_SIZE_EXCEEDED", f"{action['action_id']} changes by {action['change_pct']}%, "
                                                          f"above {settings.max_step_size_pct:g}% (G-10)")
    allocated = plan["budget"]["allocated"]
    if allocated > remaining + TOLERANCE:
        blocking = blocking or ("BUDGET_EXCEEDED", f"horizon plan {allocated:,.2f} is above the "
                                                   f"remaining budget {remaining:,.2f}")
    ios = plan.get("insertion_orders")
    if ios is None:
        grounding_ok = False
        blocking = blocking or ("GROUNDING_FAILED", "the proposal has no insertion orders")
    else:
        io_total = 0.0
        line_total = 0.0
        for io in ios:
            io_lines = 0.0
            for line in io["line_items"]:
                line_id = line["line_item_id"]
                if line_id not in known and not line_id.startswith(NEW_LINE_PREFIX):
                    grounding_ok = False
                    blocking = blocking or ("GROUNDING_FAILED",
                                            f"line item {line_id} is neither in the brief nor a new proposal (PROP-)")
                io_lines += line["budget"]
            if abs(io_lines - io["budget"]) > TOLERANCE:
                grounding_ok = False
                blocking = blocking or ("GROUNDING_FAILED",
                                        f"insertion order {io['io_id']} budget {io['budget']:,.2f} does not add to its "
                                        f"line items {io_lines:,.2f}")
            io_total += io["budget"]
            line_total += io_lines
        if abs(io_total - allocated) > TOLERANCE or abs(line_total - allocated) > TOLERANCE:
            grounding_ok = False
            blocking = blocking or ("GROUNDING_FAILED",
                                    f"insertion orders {io_total:,.2f} and line items {line_total:,.2f} must add to the "
                                    f"horizon total {allocated:,.2f}")
    for g in plan["guardrails"]:
        if g["status"] == "fail":
            warnings.append(f"guardrail {g['metric']} failed: observed {g['observed_value']}")
    if plan["optimization_window"]["analysis_days"] < settings.default_window_days:
        warnings.append(f"analysis used {plan['optimization_window']['analysis_days']} days (file holds fewer than the "
                        f"requested window)")
    return blocking, warnings, grounding_ok
