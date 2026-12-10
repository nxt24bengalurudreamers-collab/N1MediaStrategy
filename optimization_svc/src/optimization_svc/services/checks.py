"""Code checks on a plan before it is saved: grounding, tracking first, step size and budget (G-10, G-11).

A blocking failure saves the version as invalid and sends the run to needs_review. Warnings never block.
The first blocking failure found is reported; later ones are not listed.
"""
from __future__ import annotations

from ..models.constants import STEP_ROUNDING_PCT, TOLERANCE


def checks(plan: dict, analysis: dict, settings) -> tuple[tuple[str, str] | None, list[str], bool]:
    """Returns (blocking failure as (code, message) or None, warnings, grounding_ok)."""
    diagnosis = {d["line_item_id"]: d for d in analysis["diagnosis"]}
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
    if plan["budget"]["allocated"] > remaining + TOLERANCE:
        blocking = blocking or ("BUDGET_EXCEEDED", f"horizon plan {plan['budget']['allocated']:,.2f} is above the "
                                                   f"remaining budget {remaining:,.2f}")
    for g in plan["guardrails"]:
        if g["status"] == "fail":
            warnings.append(f"guardrail {g['metric']} failed: observed {g['observed_value']}")
    if plan["optimization_window"]["analysis_days"] < settings.default_window_days:
        warnings.append(f"analysis used {plan['optimization_window']['analysis_days']} days (file holds fewer than the "
                        f"requested window)")
    return blocking, warnings, grounding_ok
