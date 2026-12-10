"""Pivot tables built from the parsed daily rows: by line item, by day and by channel type, plus CSV bytes.

Every pivot sums the same rows, so its totals match the daily file (checked in tests/test_pivots.py).
"""
from __future__ import annotations

import csv
import datetime as dt
import io
from collections import defaultdict


def _sum(rows: list[dict], key: str) -> float:
    return round(sum(r[key] for r in rows), 4)


def pivot_line_item(rows: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["li_id"]].append(r)
    out = []
    for li_id, items in sorted(groups.items()):
        cost, conv = _sum(items, "cost"), _sum(items, "conversions")
        clicks, impr = _sum(items, "clicks"), _sum(items, "impressions")
        viewable, starts, completes = _sum(items, "viewable"), _sum(items, "starts"), _sum(items, "completes")
        out.append({
            "line_item_id": li_id, "line_item": items[0]["li_name"], "line_item_type": items[0]["li_type"],
            "days": len({r["date"] for r in items}), "impressions": impr, "clicks": clicks,
            "ctr": round(clicks / impr, 6) if impr else None,
            "conversions": conv, "cost": cost, "revenue": _sum(items, "revenue"),
            "cpa": round(cost / conv, 4) if conv else None,
            "viewable_impressions": viewable,
            "viewability": round(viewable / _sum(items, "measurable"), 4) if _sum(items, "measurable") else None,
            "vcpm": round(cost / viewable * 1000, 4) if viewable else None,
            "video_starts": starts, "video_completes": completes,
            "completion_rate": round(completes / starts, 4) if starts else None,
        })
    return out


def pivot_day(rows: list[dict]) -> list[dict]:
    groups: dict[dt.date, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["date"]].append(r)
    return [{"date": d.isoformat(), "line_items": len({r["li_id"] for r in items}),
             "impressions": _sum(items, "impressions"), "clicks": _sum(items, "clicks"),
             "conversions": _sum(items, "conversions"), "cost": _sum(items, "cost"),
             "revenue": _sum(items, "revenue")} for d, items in sorted(groups.items())]


def pivot_channel(rows: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["li_type"]].append(r)
    return [{"line_item_type": t, "line_items": len({r["li_id"] for r in items}),
             "impressions": _sum(items, "impressions"), "clicks": _sum(items, "clicks"),
             "conversions": _sum(items, "conversions"), "cost": _sum(items, "cost"),
             "revenue": _sum(items, "revenue")} for t, items in sorted(groups.items())]


def to_csv(records: list[dict]) -> bytes:
    if not records:
        return b""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(records[0].keys()))
    writer.writeheader()
    writer.writerows(records)
    return buffer.getvalue().encode("utf-8")
