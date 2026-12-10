"""Pivot tables: arithmetic on synthetic rows, and totals that equal the expected summaries of DS01 and DS02."""
from __future__ import annotations

import csv
import datetime as dt
import io

import pytest

from optimization_svc.analytics.pivots import pivot_channel, pivot_day, pivot_line_item, to_csv


def row(day: int, li_id: str, li_type: str = "Display", cost: float = 10.0, conv: float = 1.0,
        revenue: float = 20.0, impressions: float = 1000.0, clicks: float = 5.0, viewable: float = 800.0,
        measurable: float = 900.0, starts: float = 0.0, completes: float = 0.0) -> dict:
    return {"date": dt.date(2026, 11, day), "li_id": li_id, "li_name": f"Name {li_id}", "li_type": li_type,
            "impressions": impressions, "clicks": clicks, "conversions": conv, "cost": cost, "revenue": revenue,
            "viewable": viewable, "measurable": measurable, "starts": starts, "completes": completes}


def test_line_item_pivot_sums_and_ratios():
    rows = [row(15, "A", cost=100.0, conv=4.0, revenue=300.0, viewable=500.0, measurable=600.0),
            row(16, "A", cost=50.0, conv=0.0, revenue=100.0, viewable=250.0, measurable=300.0),
            row(15, "B", cost=10.0, conv=0.0, revenue=5.0)]
    lines = {item["line_item_id"]: item for item in pivot_line_item(rows)}
    a = lines["A"]
    assert a["days"] == 2
    assert a["cost"] == 150.0
    assert a["conversions"] == 4.0
    assert a["revenue"] == 400.0
    assert a["cpa"] == 37.5
    assert a["viewability"] == round(750.0 / 900.0, 4)
    assert a["vcpm"] == round(150.0 / 750.0 * 1000, 4)
    assert lines["B"]["cpa"] is None
    assert lines["B"]["ctr"] == round(5.0 / 1000.0, 6)


def test_day_and_channel_pivots_add_up_to_the_same_cost():
    rows = [row(15, "A", li_type="Display", cost=10.0), row(15, "B", li_type="Online Video", cost=20.0),
            row(16, "A", li_type="Display", cost=30.0)]
    by_day = pivot_day(rows)
    by_channel = pivot_channel(rows)
    assert [d["date"] for d in by_day] == ["2026-11-15", "2026-11-16"]
    assert by_day[0]["line_items"] == 2
    assert sum(d["cost"] for d in by_day) == 60.0
    assert sum(c["cost"] for c in by_channel) == 60.0
    assert {c["line_item_type"]: c["line_items"] for c in by_channel} == {"Display": 1, "Online Video": 1}


def test_csv_export_has_a_header_and_one_line_per_record():
    records = pivot_day([row(15, "A"), row(16, "A")])
    text = to_csv(records).decode("utf-8")
    parsed = list(csv.DictReader(io.StringIO(text)))
    assert list(parsed[0].keys()) == list(records[0].keys())
    assert len(parsed) == 2
    assert to_csv([]) == b""


@pytest.mark.parametrize("name", ["expected_ds01", "expected_ds02"])
def test_pack_totals_match_the_fixture(name, request, analyse_pack):
    expected = request.getfixturevalue(name)
    run = analyse_pack(expected)
    pivots = expected["pivots"]
    assert len(run["line_items"]) == pivots["pivot_line_item_rows"]
    assert len(run["days"]) == pivots["pivot_day_rows"]
    assert len(run["channels"]) == pivots["pivot_channel_rows"]
    assert len({r["date"] for r in run["rows"]}) == pivots["days"]
    assert sum(item["cost"] for item in run["line_items"]) == pytest.approx(pivots["total_cost"], abs=0.005)
    assert sum(item["conversions"] for item in run["line_items"]) == pytest.approx(pivots["total_conversions"], abs=0.005)
    assert sum(item["revenue"] for item in run["line_items"]) == pytest.approx(pivots["total_revenue"], abs=0.005)
    # Every pivot is a different grouping of the same rows, so each total must agree with the line item total.
    assert sum(day["cost"] for day in run["days"]) == pytest.approx(pivots["total_cost"], abs=0.005)
    assert sum(ch["cost"] for ch in run["channels"]) == pytest.approx(pivots["total_cost"], abs=0.005)
