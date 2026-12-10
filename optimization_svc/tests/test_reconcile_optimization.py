"""Code sets the money in optimization plans (services/assembly.py reconcile_insertion_orders; decision D-059)."""
from __future__ import annotations

from optimization_svc.services.assembly import reconcile_insertion_orders

WINDOW = {"horizon_start": "2026-11-25", "horizon_end": "2026-12-09"}
REF = {"insertion_orders": [{"io_id": "IO-1", "name": "IO one", "budget": 1000.0, "pacing": "even",
                             "line_items": [{"line_item_id": "L1", "name": "Line 1", "channel": "programmatic",
                                             "type": "Video", "budget": 600.0, "kpi_name": "CPCV", "kpi_target": 0.02,
                                             "kpi_direction": "lower_is_better", "frequency_cap_per_week": 3}]}]}


def action(line: str, frm: float, to: float) -> dict:
    return {"line_item_id": line, "from_amount": frm, "to_amount": to}


def test_line_budgets_come_from_the_actions_and_orders_add_up():
    model = [{"io_id": "IO-1", "budget": 999.0, "line_items": [{"line_item_id": "L1", "budget": 555.0}]}]
    orders = reconcile_insertion_orders(model, [action("L1", 500.0, 520.0)], REF, WINDOW)
    assert orders[0]["line_items"][0]["budget"] == 520.0
    assert orders[0]["budget"] == 520.0
    assert orders[0]["line_items"][0]["start_date"] == "2026-11-25"
    assert orders[0]["line_items"][0]["status"] == "resized"


def test_a_line_with_no_action_is_dropped_even_if_the_model_listed_it():
    model = [{"io_id": "PROP-9", "budget": 40.0, "line_items": [{"line_item_id": "PROP-L1", "budget": 40.0}]}]
    orders = reconcile_insertion_orders(model, [action("L1", 500.0, 500.0)], REF, WINDOW)
    ids = [li["line_item_id"] for io in orders for li in io["line_items"]]
    assert ids == ["L1"]
    assert sum(io["budget"] for io in orders) == 500.0


def test_a_line_left_out_by_the_model_is_added_from_the_brief():
    orders = reconcile_insertion_orders([], [action("L1", 500.0, 480.0)], REF, WINDOW)
    line = orders[0]["line_items"][0]
    assert orders[0]["io_id"] == "IO-1" and line["line_item_id"] == "L1"
    assert line["kpi"]["name"] == "CPCV" and line["basis"] == "brief"
    assert line["budget"] == 480.0


def test_no_actions_and_no_orders_gives_none():
    assert reconcile_insertion_orders(None, [], REF, WINDOW) is None