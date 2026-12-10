"""DS01 and DS02 numbers equal the expected fixtures (default window 15 days, default horizon 15 days).

The fixtures are fixed by a verified run of the V1 code. If one of these tests fails after a change, the analysis
result changed: decide whether the change is intended, then update the fixture and the decision log in the same change.
"""
from __future__ import annotations

import pytest

DATASETS = ["expected_ds01", "expected_ds02"]


@pytest.mark.parametrize("name", DATASETS)
def test_daily_file_facts(name, request, analyse_pack):
    expected = request.getfixturevalue(name)
    run = analyse_pack(expected)
    facts = expected["daily_file_facts"]
    assert len(run["rows"]) == facts["data_rows"]
    assert run["daily"]["footer_rows_skipped"] == facts["footer_rows_skipped"]
    dates = sorted({r["date"] for r in run["rows"]})
    assert len(dates) == facts["dates"]
    assert dates[0].isoformat() == facts["first_date"]
    assert dates[-1].isoformat() == facts["last_date"]


@pytest.mark.parametrize("name", DATASETS)
def test_window_and_horizon(name, request, analyse_pack):
    expected = request.getfixturevalue(name)
    run = analyse_pack(expected, window_days=expected["requested"]["window_days"],
                       horizon_days=expected["requested"]["horizon_days"])
    window = run["result"]["window"]
    want = expected["window"]
    assert window["analysis_start"] == want["analysis_start"]
    assert window["analysis_end"] == want["analysis_end"]
    assert window["analysis_days"] == want["analysis_days"]
    assert window["horizon_start"] == want["horizon_start"]
    assert window["horizon_end"] == want["horizon_end"]
    assert window["horizon_days"] == want["horizon_days"]


@pytest.mark.parametrize("name", DATASETS)
def test_line_pacing_kpi_index_and_quadrant(name, request, analyse_pack):
    expected = request.getfixturevalue(name)
    run = analyse_pack(expected)
    diagnosis = {d["line_item_id"]: d for d in run["result"]["diagnosis"]}
    assert sorted(diagnosis) == sorted(line["line_item_id"] for line in expected["lines"])
    for line in expected["lines"]:
        got = diagnosis[line["line_item_id"]]
        assert round(got["pacing_pct"], 2) == line["pacing_pct"], line["line_item_id"]
        assert got["pace_status"] == line["pace_status"], line["line_item_id"]
        assert got["kpi_index"] == pytest.approx(line["kpi_index"], abs=1e-4), line["line_item_id"]
        assert got["kpi_status"] == line["kpi_status"], line["line_item_id"]
        assert got["quadrant"] == line["quadrant"], line["line_item_id"]
        assert got["tracking_break"] is line["tracking_break"], line["line_item_id"]


@pytest.mark.parametrize("name", DATASETS)
def test_campaign_remaining_counts_and_tracking_breaks(name, request, analyse_pack):
    expected = request.getfixturevalue(name)
    result = analyse_pack(expected)["result"]
    assert result["campaign_remaining"] == pytest.approx(expected["campaign_remaining"], abs=0.005)
    assert result["counts"] == expected["quadrant_counts"]
    assert sum(1 for d in result["diagnosis"] if d["tracking_break"]) == expected["tracking_break_count"]


@pytest.mark.parametrize("name", DATASETS)
def test_guardrails(name, request, analyse_pack):
    expected = request.getfixturevalue(name)
    guardrails = analyse_pack(expected)["result"]["guardrails"]
    assert [g["metric"] for g in guardrails] == [g["metric"] for g in expected["guardrails"]]
    for got, want in zip(guardrails, expected["guardrails"]):
        assert got["status"] == want["status"], want["metric"]
        if want["observed_value"] is None:
            assert got["observed_value"] is None
        else:
            assert got["observed_value"] == pytest.approx(want["observed_value"], abs=1e-4)
