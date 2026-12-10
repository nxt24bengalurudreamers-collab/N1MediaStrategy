"""Pivot tables per dimension and the analysis to date on DS01 simplified (doc/data/optimization_v1_pipeline.md 4-5).

Expected values were computed by hand from the CSV files: every file adds to 76,560.18 USD of spend over 10 days
(15 to 24 Nov 2026) of a 30-day flight with a 235,300 USD budget; the display line fails the 70% viewability guardrail.
"""
from __future__ import annotations

import pandas as pd
import pytest

from optimization_svc.analytics.kpis import kpi_index, kpi_key_for, to_number
from optimization_svc.analytics.pacing import stage_for


def test_text_cells_become_numbers():
    values = to_number(pd.Series(["1,234", "96.37%", "", "x"]))
    assert values[0] == 1234 and round(values[1], 4) == 0.9637 and pd.isna(values[2]) and pd.isna(values[3])


def test_kpi_index_follows_the_brief_rule():
    assert kpi_index(0.5, 1.0, "lower_is_better") == 2.0
    assert kpi_index(0.9, 1.0, "higher_is_better") == 0.9
    assert kpi_index(None, 1.0, "higher_is_better") is None


def test_brief_kpi_names_map_to_pivot_kpis(ds01_inputs):
    defs = ds01_inputs["defs"]
    assert [kpi_key_for(n, defs) for n in ("Video completion rate", "CPCV", "CPV", "vCPM", "Reach")] == \
        ["vcr", "cpcv", "cpv", "vcpm", None]


def test_each_dimension_has_its_own_pivot_and_all_reconcile(ds01_inputs):
    pivots = ds01_inputs["pivots"]
    assert set(pivots) == {"creative", "device", "geography"}
    for pivot in pivots.values():
        assert pivot["total"]["spend"] == pytest.approx(76560.18, abs=0.01)
        assert sum(r["spend"] for r in pivot["rows"]) == pytest.approx(76560.18, abs=0.05)
    assert pivots["geography"]["group_by"] == ["Country", "Region"]          # no device or creative columns
    assert pivots["device"]["group_by"] == ["Device Type", "Environment"]
    assert len(pivots["creative"]["rows"]) == 7 and len(pivots["geography"]["rows"]) == 7


def test_a_kpi_is_only_computed_when_its_columns_exist(ds01_inputs):
    geo = ds01_inputs["pivots"]["geography"]
    assert "viewability" not in geo["kpis"] and "vcr" not in geo["kpis"]
    assert {u["key"] for u in geo["unavailable_kpis"]} >= {"viewability", "vcr", "cpcv"}
    assert "vcr" in ds01_inputs["pivots"]["creative"]["kpis"]


def test_campaign_pacing_and_remaining_budget(ds01_inputs):
    a = ds01_inputs["analysis"]
    c = a["campaign"]
    assert a["as_of"]["days_elapsed"] == 10 and a["as_of"]["days_remaining"] == 20
    assert c["spend_to_date"] == pytest.approx(76560.18, abs=0.01)
    assert c["expected_spend_to_date"] == pytest.approx(78433.33, abs=0.01)
    assert c["pacing_pct"] == 97.6 and c["pace_status"] == "on_track"
    assert c["remaining_budget"] == pytest.approx(158739.82, abs=0.01)


def test_line_item_kpis_against_brief_targets(ds01_inputs):
    lines = {l["name"]: l for l in ds01_inputs["analysis"]["line_items"]}
    ctv = lines["NWS_US_UF_CTV_Premium_PG"]
    assert ctv["kpi"]["key"] == "vcr" and ctv["kpi"]["actual_to_date"] == pytest.approx(0.9497, abs=1e-4)
    assert ctv["viewability_guardrail"] is None                               # CTV is out of the viewability rule
    display = lines["NWS_US_RX_Prospecting_Display_InMarket"]
    assert display["kpi"]["status"] == "good"
    assert display["viewability_guardrail"]["status"] == "fail"
    assert display["viewability_guardrail"]["observed"] == pytest.approx(0.6631, abs=1e-4)
    assert all(l["kpi"]["index_trailing"] is not None for l in lines.values())


def test_guardrail_failure_drives_the_code_signal(ds01_inputs):
    a = ds01_inputs["analysis"]
    assert a["code_signal"] == "very_necessary"
    statuses = {g["metric"]: g["status"] for g in a["guardrails"]}
    assert statuses["Viewability (minimum)"] == "fail"
    assert statuses["Invalid traffic, IVT (maximum)"] == "not_evaluated"
    assert [w["line_item_id"] for w in a["not_working"]] == ["449510515"]


def test_funnel_stage_from_insertion_order_name(ds01_inputs):
    cfg = ds01_inputs["cfg"]
    assert stage_for("NWS_US_UF_UpperFunnelReach_Nov26", "awareness", cfg) == "awareness"
    assert stage_for("ACME_Retargeting_Q4", "awareness", cfg) == "conversion"
    assert stage_for("Plain name", "consideration", cfg) == "consideration"
    assert {s["stage"] for s in ds01_inputs["analysis"]["stages"]} == {"awareness"}


def test_highlights_name_best_and_worst_values(ds01_inputs):
    hl = ds01_inputs["highlights"]
    assert hl and {h["rank"] for h in hl} == {"best", "worst"}
    assert all(h["dimension"] in ("creative", "device", "geography") for h in hl)
