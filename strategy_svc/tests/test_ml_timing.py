"""ML timing forecast: tool result, gates, latency budget and its place in the plan (doc/architecture/21).

Uses the committed synthetic history (strategy_svc/data/ml_timing_history_v1.csv). No HTTP for the unit part.
"""
import time
from dataclasses import replace

import pytest

from strategy_svc.ingest.extractors import extract
from strategy_svc.ingest.profile import read_profile
from strategy_svc.ml import tool as ml_tool
from strategy_svc.ml.config import ml_config
from strategy_svc.ml.schema import COLUMNS

from api_helpers import DS01_BRIEF

CFG = ml_config()
FMCG = {"domain": "FMCG", "subdomain": "Snacks", "objective": "Awareness", "market": "US",
        "flight_start": "2026-11-15", "flight_days": 30}


@pytest.fixture(scope="module")
def result():
    return ml_tool.run_tool(FMCG, CFG)


def test_dataset_has_24_columns_and_1000_rows():
    import pandas as pd
    from strategy_svc.services.config import resolve
    frame = pd.read_csv(resolve(CFG.data_file))
    assert list(frame.columns) == COLUMNS and len(COLUMNS) == 24
    assert len(frame) == 1000


def test_result_has_four_layers_and_three_models(result):
    assert result["status"] == "ok"
    assert set(result["layers"]) == {"observed", "analysed", "proposed", "justified"}
    assert set(result["layers"]["analysed"]["per_model"]) == {"lightgbm", "random_forest", "neural_net"}
    assert result["layers"]["observed"]["data_kind"].startswith("synthetic")


def test_shift_stays_inside_the_window(result):
    p = result["layers"]["proposed"]
    assert abs(p["shift_days"]) <= CFG.shift_max_days
    assert len(result["layers"]["analysed"]["start_curve"]) == 2 * CFG.shift_max_days + 1


def test_models_beat_the_mean_baseline(result):
    a = result["layers"]["analysed"]
    assert a["ensemble_holdout"]["holdout_mae"] < a["baseline_mae_predict_mean"]


def test_mistimed_launch_moves_towards_the_peak():
    """Synthetic truth: electronics peak late November; a 2 December start should move earlier."""
    r = ml_tool.run_tool({"domain": "Consumer electronics", "subdomain": "Audio", "objective": "Conversion",
                          "market": "UK", "flight_start": "2026-12-02", "flight_days": 21}, CFG)
    assert r["layers"]["proposed"]["shift_days"] < 0


def test_unknown_domain_is_low_confidence():
    r = ml_tool.run_tool({**FMCG, "domain": "Pet care"}, CFG)
    assert r["status"] == "ok" and r["layers"]["justified"]["confidence"] == "low"


def test_missing_date_and_disabled_flag_are_unavailable():
    assert ml_tool.run_tool({"domain": "FMCG"}, CFG)["status"] == "unavailable"
    assert ml_tool.run_tool(FMCG, replace(CFG, enabled=False))["status"] == "unavailable"


def test_timeout_returns_unavailable():
    slow = replace(CFG, timeout_seconds=0.0)
    out = ml_tool.collect(ml_tool.submit(FMCG, slow), slow, FMCG)
    assert out["status"] == "unavailable" and "ML_FORECAST_TIMEOUT_SECONDS" in out["reason"]


def test_warm_call_is_inside_the_latency_budget(result):
    started = time.perf_counter()
    ml_tool.run_tool(FMCG, CFG)
    assert time.perf_counter() - started < CFG.timeout_seconds


@pytest.mark.skipif(not DS01_BRIEF.exists(), reason="simplified DS01 pack is not present")
def test_arguments_come_from_the_brief_cells():
    brief = extract(DS01_BRIEF.name, DS01_BRIEF.read_bytes())
    args = ml_tool.args_from_brief(read_profile(brief), brief)
    assert args["domain"] == "FMCG" and args["flight_start"] == "2026-11-15" and args["flight_days"] == 30
    assert args["sources"]["flight_start"] == "IO Summary!B12"


def test_plan_section_falls_back_to_ml_only(result):
    section = ml_tool.plan_section(result, None)
    assert section["kind"] == "projection" and section["recommendation"]["source"] == "ml_only"
    adopted = ml_tool.plan_section(result, {"start_date": "2026-11-15", "decision": "keep"})
    assert adopted["recommendation"]["source"] == "strategy_model_using_ml"
    assert ml_tool.plan_section(ml_tool.unavailable("x"), None)["recommendation"] is None


def test_tool_spec_is_a_function_tool():
    spec = ml_tool.TOOL_SPEC
    assert spec["type"] == "function" and spec["function"]["name"] == "ml_timing_forecast"
    assert spec["function"]["parameters"]["required"] == ["domain", "flight_start"]
