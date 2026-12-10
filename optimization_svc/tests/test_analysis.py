"""Analysis rules: pacing band, KPI index, KPI actuals from config, quadrant table, tracking break, envelope, guardrail."""
from __future__ import annotations

import datetime as dt
import json

import pytest

from optimization_svc.analytics import analysis as analysis_mod
from optimization_svc.analytics.analysis import (analyse, classify_quadrant, evaluate_guardrails, find_kpi,
                                                 horizon_envelope, kpi_actual, kpi_definitions_path, kpi_index,
                                                 load_kpi_definitions, pacing_status, viewability)
from optimization_svc.models.window import plan_horizon, select_window
from platform_svc.common.helpers import ApiError
from platform_svc.common.settings import PROJECT_ROOT, Settings


def row(day: int, li_id: str, li_type: str = "Display", cost: float = 0.0, conv: float = 0.0,
        revenue: float = 0.0, clicks: float = 0.0, impressions: float = 0.0, viewable: float = 0.0,
        measurable: float = 0.0, starts: float = 0.0, completes: float = 0.0) -> dict:
    return {"date": dt.date(2026, 11, day), "li_id": li_id, "li_name": f"Name {li_id}", "li_type": li_type,
            "impressions": impressions, "clicks": clicks, "conversions": conv, "cost": cost, "revenue": revenue,
            "viewable": viewable, "measurable": measurable, "starts": starts, "completes": completes}


# ---- pacing, KPI index and quadrant -----------------------------------------------------------------------
@pytest.mark.parametrize("pacing, expected", [(None, "not_evaluated"), (89.99, "under"), (90.0, "on_track"),
                                              (100.0, "on_track"), (110.0, "on_track"), (110.01, "over")])
def test_pacing_band_edges(pacing, expected):
    assert pacing_status(pacing, 90.0, 110.0) == expected


def test_kpi_index_for_lower_is_better_is_target_over_actual():
    assert kpi_index(2.0, 1.0, "lower_is_better") == 0.5
    assert kpi_index(3.0, 1.0, "lower_is_better") == round(1 / 3, 4)


def test_kpi_index_for_higher_is_better_is_actual_over_target():
    assert kpi_index(2.0, 1.0, "higher_is_better") == 2.0
    assert kpi_index(0.4, 0.5, "higher_is_better") == 0.8


@pytest.mark.parametrize("actual, target", [(None, 1.0), (2.0, None), (0.0, 1.0), (2.0, 0.0)])
def test_kpi_index_is_none_when_an_input_is_missing_or_zero(actual, target):
    assert kpi_index(actual, target, "lower_is_better") is None


@pytest.mark.parametrize("quadrant_input, expected", [
    (("on_track", "good", False), "Q1"),
    (("on_track", "low", False), "Q2"),
    (("under", "good", False), "Q3"),
    (("under", "low", False), "Q4"),
    (("on_track", "good", True), "not_classified"),
    (("not_evaluated", "good", False), "not_classified"),
    (("on_track", "not_evaluated", False), "not_classified"),
])
def test_quadrant_table(quadrant_input, expected):
    assert classify_quadrant(*quadrant_input) == expected


# ---- KPI definitions from config --------------------------------------------------------------------------
def test_config_lists_the_five_supported_kpis():
    keys = {kpi.key: kpi for kpi in load_kpi_definitions()}
    assert set(keys) == {"cpa", "cpcv", "cpv", "vcpm", "video completion rate"}
    assert keys["cpa"].direction_default == "lower_is_better"
    assert keys["video completion rate"].direction_default == "higher_is_better"
    assert keys["video completion rate"].aliases == ("vcr", "completion rate")
    assert [k for k, v in keys.items() if v.tracking_break_applies] == ["cpa"]


def test_kpi_definitions_path_defaults_and_honours_the_environment(monkeypatch, tmp_path):
    monkeypatch.delenv("KPI_DEFINITIONS_FILE", raising=False)
    assert kpi_definitions_path() == PROJECT_ROOT / "optimization_svc" / "config" / "kpi_definitions.json"
    custom = tmp_path / "kpis.json"
    monkeypatch.setenv("KPI_DEFINITIONS_FILE", str(custom))
    assert kpi_definitions_path() == custom


def test_config_with_an_unknown_source_column_is_rejected(monkeypatch, tmp_path):
    bad = {"kpis": [{"key": "bad", "aliases": [], "formula": "x", "direction_default": "lower_is_better",
                     "numerator": "cost", "denominator": "impressions_of_nothing", "scale": 1,
                     "source_columns": ["cost", "impressions_of_nothing"], "tracking_break_applies": False}]}
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setenv("KPI_DEFINITIONS_FILE", str(path))
    with pytest.raises(ValueError):
        load_kpi_definitions()


def test_find_kpi_is_case_and_space_insensitive_and_knows_aliases():
    assert find_kpi("  Video Completion Rate ").key == "video completion rate"
    assert find_kpi("VCR").key == "video completion rate"
    assert find_kpi("cpcv").key == "cpcv"
    assert find_kpi("ROAS") is None
    assert find_kpi("") is None


@pytest.mark.parametrize("name, rows, expected", [
    ("CPA", [{"cost": 100.0, "conversions": 4.0, "starts": 0.0, "completes": 0.0, "viewable": 0.0}], 25.0),
    ("CPA", [{"cost": 100.0, "conversions": 0.0, "starts": 0.0, "completes": 0.0, "viewable": 0.0}], None),
    ("CPCV", [{"cost": 100.0, "conversions": 0.0, "starts": 0.0, "completes": 20.0, "viewable": 0.0}], 5.0),
    ("CPV", [{"cost": 100.0, "conversions": 0.0, "starts": 50.0, "completes": 0.0, "viewable": 0.0}], 2.0),
    ("vCPM", [{"cost": 10.0, "conversions": 0.0, "starts": 0.0, "completes": 0.0, "viewable": 2000.0}], 5.0),
    ("Video completion rate", [{"cost": 0.0, "conversions": 0.0, "starts": 100.0, "completes": 30.0,
                                "viewable": 0.0}], 0.3),
    ("completion rate", [{"cost": 0.0, "conversions": 0.0, "starts": 100.0, "completes": 30.0, "viewable": 0.0}], 0.3),
    ("ROAS", [{"cost": 100.0, "conversions": 4.0, "starts": 0.0, "completes": 0.0, "viewable": 0.0}], None),
])
def test_kpi_actual_from_the_config_formulas(name, rows, expected):
    actual = kpi_actual(name, rows)
    if expected is None:
        assert actual is None
    else:
        assert actual == pytest.approx(expected)


# ---- window, horizon and envelope -------------------------------------------------------------------------
def test_window_keeps_the_last_dates_or_all_of_them_when_short():
    dates = [dt.date(2026, 11, d) for d in range(10, 30)]
    window = select_window(dates, 15)
    assert window.days == 15 and window.start == dt.date(2026, 11, 15) and window.end == dt.date(2026, 11, 29)
    assert window.last(3) == (dt.date(2026, 11, 27), dt.date(2026, 11, 28), dt.date(2026, 11, 29))
    short = select_window(dates[:4], 15)
    assert short.days == 4


def test_horizon_is_capped_at_the_flight_end():
    capped = plan_horizon(dt.date(2026, 11, 29), 15, dt.date(2026, 12, 9))
    assert (capped.start, capped.end, capped.days) == (dt.date(2026, 11, 30), dt.date(2026, 12, 9), 10)
    full = plan_horizon(dt.date(2026, 11, 24), 15, dt.date(2026, 12, 14))
    assert (full.start, full.end, full.days) == (dt.date(2026, 11, 25), dt.date(2026, 12, 9), 15)


def test_envelope_is_clipped_to_the_step_size():
    low, high, target = horizon_envelope(1000.0, 5000.0, 10000.0, 0.2)
    assert (low, high) == (800.0, 1200.0)
    assert target == 1200.0
    _, _, target_low = horizon_envelope(1000.0, 100.0, 10000.0, 0.2)
    assert target_low == 800.0
    _, _, target_mid = horizon_envelope(1000.0, 1000.0, 10000.0, 0.2)
    assert target_mid == 1000.0


def test_envelope_is_clipped_to_the_remaining_budget():
    low, high, target = horizon_envelope(1000.0, 1100.0, 900.0, 0.2)
    assert high == 1200.0
    assert target == 900.0


# ---- viewability guardrail --------------------------------------------------------------------------------
def test_viewability_excludes_connected_tv():
    rows = [row(15, "A", "Display", viewable=800.0, measurable=900.0),
            row(15, "B", "Connected TV", viewable=0.0, measurable=1000.0)]
    assert viewability(rows) == round(800.0 / 900.0, 4)
    assert viewability([row(15, "B", "Connected TV", measurable=1000.0)]) is None


def test_viewability_guardrail_pass_fail_and_not_evaluated():
    guardrails = [{"metric": "Viewability (minimum)", "operator": ">=", "threshold": 0.7, "applies_to": "non-CTV"},
                  {"metric": "Invalid traffic, IVT (maximum)", "operator": "<=", "threshold": 0.02,
                   "applies_to": "all"}]
    failed = evaluate_guardrails(guardrails, 0.6938)
    assert [g["status"] for g in failed] == ["fail", "not_evaluated"]
    assert failed[0]["observed_value"] == 0.6938
    passed = evaluate_guardrails(guardrails, 0.75)
    assert passed[0]["status"] == "pass"
    assert [g["guardrail_id"] for g in passed] == ["G-01", "G-02"]
    assert evaluate_guardrails(guardrails, None)[0]["status"] == "not_evaluated"


# ---- analyse on synthetic rows ----------------------------------------------------------------------------
def synthetic_brief() -> dict:
    return {
        "flight_start": dt.date(2026, 11, 1), "flight_end": dt.date(2026, 11, 30), "flight_days": 30,
        "flight_days_elapsed": None, "total_budget": 1000.0, "currency": "USD",
        "sources": {"total_budget": "IO Summary!row 1", "flight_start": "IO Summary!row 2",
                    "flight_end": "IO Summary!row 3", "flight_days": "IO Summary!row 4"},
        "line_items": [
            {"line_item_id": "A", "budget": 600.0, "kpi_name": "CPA", "kpi_target": 10.0,
             "kpi_direction": "lower_is_better", "source": "Line Items!row 2"},
            {"line_item_id": "B", "budget": 400.0, "kpi_name": "Video completion rate", "kpi_target": 0.5,
             "kpi_direction": "higher_is_better", "source": "Line Items!row 3"},
        ],
        "guardrails": [{"metric": "Viewability (minimum)", "operator": ">=", "threshold": 0.5,
                        "applies_to": "non-CTV"}],
    }


def synthetic_rows() -> list[dict]:
    rows = []
    for day in range(10, 15):
        # Line A: 150 clicks a day and no conversions: a tracking break.
        rows.append(row(day, "A", cost=40.0, conv=0.0, revenue=5.0, clicks=150.0, impressions=5000.0,
                        viewable=300.0, measurable=900.0))
        # Line B: video line, completion rate 0.4 against a target of 0.5 (low), behind pace.
        rows.append(row(day, "B", "Online Video", cost=30.0, conv=2.0, revenue=10.0, clicks=50.0,
                        impressions=4000.0, viewable=300.0, measurable=900.0, starts=100.0, completes=40.0))
        # Line C: not in the reference brief.
        rows.append(row(day, "C", cost=5.0, conv=1.0, revenue=0.0, clicks=10.0, impressions=500.0))
    return rows


def run_synthetic(window_days: int = 15, horizon_days: int = 15) -> dict:
    return analyse(synthetic_rows(), synthetic_brief(), window_days, horizon_days, Settings(), "synthetic.csv", 0)


def test_tracking_break_makes_the_line_not_classified():
    result = run_synthetic()
    diag = {d["line_item_id"]: d for d in result["diagnosis"]}
    assert diag["A"]["tracking_break"] is True
    assert diag["A"]["quadrant"] == "not_classified"
    assert diag["B"]["tracking_break"] is False


def test_quadrant_and_status_for_a_behind_pace_low_kpi_line():
    result = run_synthetic()
    diag = {d["line_item_id"]: d for d in result["diagnosis"]}
    assert diag["B"]["pace_status"] == "under"
    assert diag["B"]["kpi_status"] == "low"
    assert diag["B"]["kpi_index"] == 0.8
    assert diag["B"]["quadrant"] == "Q4"
    assert result["counts"] == {"Q1": 0, "Q2": 0, "Q3": 0, "Q4": 1, "not_classified": 2}


def test_line_outside_the_brief_is_not_evaluated_and_warned():
    result = run_synthetic()
    diag = {d["line_item_id"]: d for d in result["diagnosis"]}
    assert diag["C"]["pace_status"] == "not_evaluated"
    assert diag["C"]["quadrant"] == "not_classified"
    assert any("line C is not in the reference brief" in w for w in result["warnings"])
    assert "C" not in result["envelopes"]


def test_envelope_target_stays_inside_the_band_and_the_remaining_budget():
    result = run_synthetic()
    for line_id, env in result["envelopes"].items():
        assert env["low"] <= env["target"] <= env["high"], line_id
        assert env["target"] <= env["remaining"], line_id
    assert result["envelopes"]["B"]["from"] == 150.0
    assert result["envelopes"]["B"]["target"] == 180.0  # needed amount clipped to the +20% step


def test_campaign_remaining_and_window_fields():
    result = run_synthetic()
    assert result["campaign_remaining"] == 925.0  # 1000 minus the cumulative revenue of 75
    window = result["window"]
    assert window["analysis_start"] == "2026-11-10" and window["analysis_end"] == "2026-11-14"
    assert window["analysis_days"] == 5 and window["horizon_days"] == 15
    assert window["horizon_end"] == "2026-11-29" and window["elapsed_days"] == 14
    assert result["window_row_count"] == 15


def test_observed_ids_are_unique_and_start_with_the_brief_facts():
    result = run_synthetic()
    ids = [item["id"] for item in result["observed"]]
    assert ids[:3] == ["O-01", "O-02", "O-03"]
    assert len(ids) == len(set(ids))
    assert result["guardrails"][0]["status"] == "fail"


def test_a_shorter_window_only_counts_its_own_days():
    result = run_synthetic(window_days=2)
    assert result["window"]["analysis_days"] == 2
    assert result["window_row_count"] == 6


def test_zero_window_is_rejected():
    with pytest.raises(ApiError) as caught:
        run_synthetic(window_days=0)
    assert caught.value.code == "VALIDATION_FAILED"


def test_kpi_names_live_in_config_not_in_the_analysis_code():
    """Names, aliases and directions come from kpi_definitions.json, so the module has no KPI-name if-chain."""
    source = (PROJECT_ROOT / "optimization_svc" / "src" / "optimization_svc" / "analytics" / "analysis.py").read_text(
        encoding="utf-8").lower()
    for literal in ('"cpa"', '"cpcv"', '"cpv"', '"vcpm"', '"video completion rate"', '"vcr"'):
        assert literal not in source
    assert analysis_mod.DEFAULT_KPI_DEFINITIONS.endswith("kpi_definitions.json")
