"""Code checks on a plan: budget, flight dates, identifiers and shares (services/checks.py).

The brief and plan here are small hand-made dictionaries, so each rule can be tested on its own.
"""
import datetime as dt

from strategy_svc.services.checks import checks


def _brief() -> dict:
    return {
        "total_budget": 1000.0,
        "flight_start": dt.date(2026, 1, 1),
        "flight_end": dt.date(2026, 1, 31),
        "ios": [{"io_id": "1001", "budget": 600.0}, {"io_id": "1002", "budget": 400.0}],
        "line_items": [{"line_item_id": "L1", "channel": "programmatic", "budget": 600.0},
                       {"line_item_id": "L2", "channel": "search", "budget": 400.0}],
    }


def _line(line_id: str, budget: float, channel: str, end: str = "2026-01-31", basis: str = "brief") -> dict:
    return {"line_item_id": line_id, "budget": budget, "channel": channel, "start_date": "2026-01-01",
            "end_date": end, "basis": basis}


def _plan() -> dict:
    return {
        "channel_split": [
            {"channel": "programmatic", "share_pct": 60.0, "amount": 600.0, "role": "lead"},
            {"channel": "search", "share_pct": 40.0, "amount": 400.0, "role": "support"},
        ],
        "insertion_orders": [
            {"io_id": "1001", "budget": 600.0, "status": "existing",
             "line_items": [_line("L1", 600.0, "programmatic")]},
            {"io_id": "1002", "budget": 400.0, "status": "existing",
             "line_items": [_line("L2", 400.0, "search")]},
        ],
    }


def test_clean_plan_has_no_blocking_result_and_no_warnings():
    blocking, warnings, grounding_ok = checks(_plan(), _brief())
    assert blocking is None
    assert warnings == []
    assert grounding_ok is True


def test_budget_exceeded_blocks_the_plan():
    plan = _plan()
    plan["channel_split"][1]["amount"] = 500.0  # allocated 1100 on a budget of 1000
    blocking, _, grounding_ok = checks(plan, _brief())
    assert blocking is not None and blocking[0] == "BUDGET_EXCEEDED"
    assert "1,100.00" in blocking[1]
    assert grounding_ok is True


def test_insertion_orders_above_budget_block_the_plan():
    plan = _plan()
    plan["insertion_orders"].append({"io_id": "PROP-IO-SOCIAL", "budget": 300.0, "status": "proposed",
                                     "line_items": [_line("PROP-SOCIAL-01", 300.0, "social", basis="assumption")]})
    blocking, _, _ = checks(plan, _brief())
    assert blocking is not None and blocking[0] == "BUDGET_EXCEEDED"


def test_brief_line_that_is_not_in_the_brief_fails_grounding():
    plan = _plan()
    plan["insertion_orders"][1]["line_items"] = [_line("L9", 400.0, "search")]
    blocking, _, grounding_ok = checks(plan, _brief())
    assert grounding_ok is False
    assert blocking == ("GROUNDING_FAILED", "line L9 is not in the brief")


def test_new_line_without_prop_id_fails_grounding():
    plan = _plan()
    plan["insertion_orders"][1]["line_items"] = [_line("NEW-1", 400.0, "search", basis="assumption")]
    blocking, _, grounding_ok = checks(plan, _brief())
    assert grounding_ok is False
    assert blocking is not None and blocking[0] == "GROUNDING_FAILED"
    assert "PROP-" in blocking[1]


def test_existing_io_that_is_not_in_the_brief_fails_grounding():
    plan = _plan()
    plan["insertion_orders"][1]["io_id"] = "9999"
    blocking, _, grounding_ok = checks(plan, _brief())
    assert grounding_ok is False
    assert blocking == ("GROUNDING_FAILED", "IO 9999 is not in the brief")


def test_line_running_past_the_flight_end_is_a_warning_not_a_block():
    plan = _plan()
    plan["insertion_orders"][0]["line_items"] = [_line("L1", 600.0, "programmatic", end="2026-02-05")]
    blocking, warnings, grounding_ok = checks(plan, _brief())
    assert blocking is None
    assert grounding_ok is True
    assert "line L1 runs outside the flight dates" in warnings


def test_shares_not_adding_to_100_and_two_leads_are_warnings():
    plan = _plan()
    plan["channel_split"][1]["share_pct"] = 30.0  # shares add to 90
    plan["channel_split"][1]["role"] = "lead"  # two leads
    _, warnings, _ = checks(plan, _brief())
    assert "channel shares add to 90.00, not 100" in warnings
    assert "exactly one channel should have the lead role" in warnings


def test_unallocated_budget_is_a_warning():
    plan = _plan()
    plan["channel_split"][1]["amount"] = 300.0  # allocated 900 of 1000
    plan["insertion_orders"][1]["budget"] = 300.0
    plan["insertion_orders"][1]["line_items"] = [_line("L2", 300.0, "search")]
    blocking, warnings, _ = checks(plan, _brief())
    assert blocking is None
    assert any("of the budget is not allocated" in w for w in warnings)
