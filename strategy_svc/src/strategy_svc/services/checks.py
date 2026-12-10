"""Code checks on a plan: budget, flight dates and identifiers (decision D-033).

Blocking results stop the version from being valid. Warnings are shown to the planner and stored with the version.
"""
from __future__ import annotations

from ..models.constants import TOLERANCE
from .facts import _iso


def checks(plan: dict, brief: dict) -> tuple[tuple[str, str] | None, list[str], bool]:
    """Budget, dates, identifiers. Returns (blocking (code, message) or None, warnings, grounding_ok)."""
    total = brief["total_budget"]
    warnings: list[str] = []
    blocking: tuple[str, str] | None = None
    brief_io = {io["io_id"]: io for io in brief["ios"]}
    brief_li = {li["line_item_id"]: li for li in brief["line_items"]}
    start, end = _iso(brief["flight_start"]), _iso(brief["flight_end"])  # strings when read back from storage
    grounding_ok = True

    allocated = round(sum(c["amount"] for c in plan["channel_split"]), 2)
    if allocated > total + TOLERANCE:
        blocking = ("BUDGET_EXCEEDED", f"allocated {allocated:,.2f} is above the budget {total:,.2f}")
    shares = sum(c["share_pct"] for c in plan["channel_split"])
    if abs(shares - 100) > 0.1:
        warnings.append(f"channel shares add to {shares:.2f}, not 100")
    if sum(1 for c in plan["channel_split"] if c["role"] == "lead") != 1:
        warnings.append("exactly one channel should have the lead role")
    if total - allocated > TOLERANCE:
        warnings.append(f"{total - allocated:,.2f} of the budget is not allocated")

    io_sum = round(sum(io["budget"] for io in plan["insertion_orders"]), 2)
    if io_sum > total + TOLERANCE:
        blocking = blocking or ("BUDGET_EXCEEDED", f"insertion orders add to {io_sum:,.2f}, above the budget")
    per_channel: dict[str, float] = {}
    for io in plan["insertion_orders"]:
        line_sum = round(sum(li["budget"] for li in io["line_items"]), 2)
        if abs(line_sum - io["budget"]) > TOLERANCE:
            warnings.append(f"IO {io['io_id']}: lines add to {line_sum:,.2f}, IO budget is {io['budget']:,.2f}")
        for li in io["line_items"]:
            per_channel[li["channel"]] = per_channel.get(li["channel"], 0) + li["budget"]
            if li["start_date"] < start or li["end_date"] > end:
                warnings.append(f"line {li['line_item_id']} runs outside the flight dates")
            if li["basis"] == "brief":
                if li["line_item_id"] not in brief_li:
                    grounding_ok = False
                    blocking = blocking or ("GROUNDING_FAILED", f"line {li['line_item_id']} is not in the brief")
            elif not li["line_item_id"].startswith("PROP-"):
                grounding_ok = False
                blocking = blocking or ("GROUNDING_FAILED", f"new line {li['line_item_id']} must use a PROP- id")
        if io["status"] == "proposed" and not io["io_id"].startswith("PROP-IO-"):
            grounding_ok = False
            blocking = blocking or ("GROUNDING_FAILED", f"new IO {io['io_id']} must use a PROP-IO- id")
        if io["status"] != "proposed" and io["io_id"] not in brief_io:
            grounding_ok = False
            blocking = blocking or ("GROUNDING_FAILED", f"IO {io['io_id']} is not in the brief")
    for entry in plan["channel_split"]:
        lines_total = round(per_channel.get(entry["channel"], 0), 2)
        if abs(lines_total - entry["amount"]) > TOLERANCE:
            warnings.append(f"{entry['channel']}: line budgets add to {lines_total:,.2f}, channel amount is "
                            f"{entry['amount']:,.2f}")
    return blocking, warnings, grounding_ok
