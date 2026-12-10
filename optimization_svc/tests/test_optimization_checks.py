"""Code checks on a plan: grounding, tracking first, step size (G-10), budget, and warnings (services/checks.py)."""
from __future__ import annotations

from optimization_svc.services.checks import checks
from platform_svc.common.settings import Settings


def action(action_id: str, line: str, action_type: str = "shift_budget", change: float = 5.0) -> dict:
    return {"action_id": action_id, "line_item_id": line, "action_type": action_type, "change_pct": change}


def plan(actions: list[dict], allocated: float, analysis_days: int = 15, guardrails: list[dict] | None = None) -> dict:
    return {"actions": actions, "budget": {"allocated": allocated}, "guardrails": guardrails or [],
            "optimization_window": {"analysis_days": analysis_days}}


ANALYSIS = {
    "diagnosis": [{"line_item_id": "L1", "tracking_break": False}, {"line_item_id": "L2", "tracking_break": True}],
    "campaign_remaining": 1000.0,
    "warnings": [],
}


def test_a_clean_plan_passes_every_check():
    blocking, warnings, grounding_ok = checks(plan([action("ACT-01", "L1", change=5.0)], 500.0), ANALYSIS, Settings())
    assert blocking is None
    assert warnings == []
    assert grounding_ok is True


def test_step_size_above_the_limit_blocks():
    blocking, _, _ = checks(plan([action("ACT-01", "L1", change=25.0)], 500.0), ANALYSIS, Settings())
    assert blocking[0] == "STEP_SIZE_EXCEEDED"
    assert "ACT-01" in blocking[1] and "G-10" in blocking[1]


def test_step_size_allows_only_rounding_above_the_limit():
    settings = Settings()
    at_edge, _, _ = checks(plan([action("ACT-01", "L1", change=20.005)], 500.0), ANALYSIS, settings)
    just_over, _, _ = checks(plan([action("ACT-01", "L1", change=20.02)], 500.0), ANALYSIS, settings)
    assert at_edge is None
    assert just_over[0] == "STEP_SIZE_EXCEEDED"


def test_step_size_is_not_checked_for_a_creative_action():
    blocking, _, _ = checks(plan([action("ACT-01", "L1", action_type="rotate_creative", change=50.0)], 500.0),
                            ANALYSIS, Settings())
    assert blocking is None


def test_budget_move_on_a_broken_tracking_line_is_blocked_first():
    blocking, _, _ = checks(plan([action("ACT-01", "L2", change=5.0)], 500.0), ANALYSIS, Settings())
    assert blocking[0] == "TRACKING_FIRST"
    assert "G-11" in blocking[1]


def test_fixing_tracking_on_a_broken_line_is_allowed():
    blocking, _, _ = checks(plan([action("ACT-01", "L2", action_type="fix_tracking", change=0.0)], 500.0),
                            ANALYSIS, Settings())
    assert blocking is None


def test_allocated_above_the_remaining_budget_blocks_beyond_the_tolerance():
    over, _, _ = checks(plan([action("ACT-01", "L1")], 1000.6), ANALYSIS, Settings())
    within, _, _ = checks(plan([action("ACT-01", "L1")], 1000.5), ANALYSIS, Settings())
    assert over[0] == "BUDGET_EXCEEDED"
    assert within is None


def test_action_on_a_line_outside_the_data_fails_grounding():
    blocking, _, grounding_ok = checks(plan([action("ACT-01", "LX")], 0.0), ANALYSIS, Settings())
    assert blocking[0] == "GROUNDING_FAILED"
    assert grounding_ok is False


def test_the_first_blocking_failure_is_reported():
    actions = [action("ACT-01", "L1", change=30.0), action("ACT-02", "L2", change=5.0)]
    blocking, _, _ = checks(plan(actions, 500.0), ANALYSIS, Settings())
    assert blocking[0] == "STEP_SIZE_EXCEEDED"


def test_failed_guardrail_and_short_window_are_warnings_not_blocks():
    guardrails = [{"metric": "Viewability (minimum)", "status": "fail", "observed_value": 0.6938}]
    blocking, warnings, grounding_ok = checks(plan([action("ACT-01", "L1")], 500.0, analysis_days=10,
                                                   guardrails=guardrails), ANALYSIS, Settings())
    assert blocking is None
    assert grounding_ok is True
    assert any("Viewability (minimum) failed: observed 0.6938" in w for w in warnings)
    assert any("analysis used 10 days" in w for w in warnings)


def test_analysis_warnings_are_carried_into_the_result():
    analysis = {**ANALYSIS, "warnings": ["line Z is not in the reference brief; pacing and KPI not evaluated"]}
    _, warnings, _ = checks(plan([action("ACT-01", "L1")], 500.0), analysis, Settings())
    assert warnings[0].startswith("line Z")
