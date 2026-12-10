"""Brief profile read by code from label/value cells (doc/data/strategy_brief_refinement_v1.md section 2).

A label is a short text cell; its value is the next non-empty cell to the right on the same row, or the cell below.
Each field keeps the cell it came from, so the observed layer can cite it.
"""
from __future__ import annotations

import re

from openpyxl.utils import column_index_from_string, get_column_letter

from .extractors import BriefExtract

# Field -> (label pattern, exclusion pattern or None, numeric value wanted)
FIELDS = {
    "total_budget": (r"\b(total|overall|campaign|gross|net)\s+(media\s+)?budget\b|\bbudget\s*(total|\(total\))",
                     None, True),
    "brand": (r"\b(advertiser|brand|client)\b", r"\bid\b|\bcode\b|\bnumber\b", False),
    "subdomain": (r"\bsub[\s-]?(vertical|domain|category|sector)\b|\bproduct\s+category\b", None, False),
    "domain": (r"\b(vertical|industry|domain|sector|category)\b", r"\bsub[\s-]?", False),
    "objective": (r"\b(campaign\s+)?objective\b", None, False),
    "market": (r"\b(market|country|geography)\b", None, False),
    "currency": (r"\bcurrency\b", None, False),
}
CURRENCY_IN_LABEL = re.compile(r"\(([A-Z]{3})\)")


def _split(address: str) -> tuple[str, int]:
    m = re.match(r"([A-Z]+)(\d+)$", address)
    return m.group(1), int(m.group(2))


def _value_for(sheet, address: str, numeric: bool):
    col, row = _split(address)
    start = column_index_from_string(col)
    for c in range(start + 1, start + 6):        # right on the same row
        addr = f"{get_column_letter(c)}{row}"
        value = sheet.cells.get(addr)
        if value is not None:
            if numeric and not isinstance(value, (int, float)):
                break
            return value, addr
    below = f"{col}{row + 1}"                     # header layout: value below the label
    value = sheet.cells.get(below)
    if value is not None and (not numeric or isinstance(value, (int, float))):
        return value, below
    return None, None


def read_profile(brief: BriefExtract) -> dict:
    found: dict[str, dict] = {}
    for sheet in brief.sheets:
        for address, value in sheet.cells.items():
            if not isinstance(value, str) or len(value) > 60:
                continue
            label = value.lower()
            for name, (pattern, exclude, numeric) in FIELDS.items():
                if name in found or not re.search(pattern, label):
                    continue
                if exclude and re.search(exclude, label):
                    continue
                if name == "domain" and re.search(FIELDS["subdomain"][0], label):
                    continue
                result, at = _value_for(sheet, address, numeric)
                if result is None:
                    continue
                found[name] = {"value": result, "cell": f"{sheet.name}!{at}", "label": value}
                if name == "total_budget" and "currency" not in found:
                    m = CURRENCY_IN_LABEL.search(value)
                    if m:
                        found["currency"] = {"value": m.group(1), "cell": f"{sheet.name}!{address}", "label": value}
                break
    profile = {name: (found[name]["value"] if name in found else None) for name in FIELDS}
    if profile["total_budget"] is not None:
        profile["total_budget"] = float(profile["total_budget"])
    profile["sources"] = {name: found[name]["cell"] for name in found}
    return profile
