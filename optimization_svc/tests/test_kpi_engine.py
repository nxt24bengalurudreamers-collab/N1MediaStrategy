"""Brute-force KPI engine on small synthetic tables (analytics/kpi_engine.py; decisions D-052, D-053)."""
from __future__ import annotations

import copy

import pandas as pd
import pytest

from optimization_svc.analytics import kpi_engine as engine


@pytest.fixture(scope="module")
def cat():
    return engine.load_catalogue()


def daily_frame() -> pd.DataFrame:
    return pd.DataFrame({
        "Date": ["2026-11-15", "2026-11-15", "2026-11-16"],
        "Partner": ["DV360", "DV360", "DV360"],
        "Line Item ID": ["L1", "L2", "L1"],
        "Impressions": ["1,000", "2,000", "1,000"],
        "Clicks": ["10", "30", "20"],
        "Total Conversions": ["1", "3", "2"],
        "Revenue (Adv Currency)": ["100", "300", "100"],
        "Total Media Cost (Advertiser Currency)": ["999", "999", "999"],
        "Active View: Viewable Impressions": ["600", "1,400", "700"],
        "Active View: Measurable Impressions": ["800", "1,800", "900"],
    })


def test_objective_names_map_to_catalogue_keys(cat):
    assert engine.objective_key("lead gen", cat) == "lead_gen"
    assert engine.objective_key("App Installs", cat) == "app_installs"
    assert engine.objective_key("awareness", cat) == "awareness"
    assert engine.objective_key("something else", cat) is None


def test_field_matching_ignores_case_and_spacing_and_prefers_the_first_candidate(cat):
    fields = engine.resolve_fields(list(daily_frame().columns), cat)
    assert fields["clicks"] == "Clicks"
    assert fields["cost"] == "Revenue (Adv Currency)"  # first candidate wins over Total Media Cost
    assert engine.resolve_fields(["  clicks  ", "REVENUE (ADV CURRENCY)"], cat) == {"clicks": "  clicks  ",
                                                                                    "cost": "REVENUE (ADV CURRENCY)"}


def test_file_role_is_the_first_role_whose_columns_are_present(cat):
    assert engine.file_role(list(daily_frame().columns), cat) == "daily_line_item"
    assert engine.file_role(["Age", "Gender", "Impressions"], cat) == "age_gender"
    assert engine.file_role(["Foo"], cat) == "other"


def test_ratios_are_computed_from_summed_numerators_and_denominators(cat):
    rows, avail = engine.compute_file("daily.csv", daily_frame(), cat, "awareness")
    total = next(r for r in rows if r["metric_key"] == "ctr" and r["dimension_key"] == "all")
    assert total["numerator"] == 60 and total["denominator"] == 4000
    assert total["metric_value"] == pytest.approx(60 / 4000)  # not the mean of the two ratios
    assert any(a["metric_key"] == "ctr" and a["status"] == "computed" for a in avail)


def test_cost_metrics_scale_and_use_the_chosen_cost_column(cat):
    rows, _ = engine.compute_file("daily.csv", daily_frame(), cat, "awareness")
    cpm = next(r for r in rows if r["metric_key"] == "cpm" and r["dimension_key"] == "all")
    assert cpm["numerator"] == 500  # Revenue column, not the Total Media Cost column
    assert cpm["metric_value"] == pytest.approx(500 / 4000 * 1000)


def test_missing_columns_are_reported_with_the_missing_fields_and_no_value(cat):
    rows, avail = engine.compute_file("daily.csv", daily_frame(), cat, None)
    video = [a for a in avail if a["metric_key"] == "video_completion_rate"][0]
    assert video["status"] == "missing_columns" and set(video["missing_fields"]) == {"video_completes", "video_starts"}
    assert not any(r["metric_key"] == "video_completion_rate" for r in rows)


def test_zero_denominator_is_a_status_not_a_value(cat):
    frame = daily_frame().assign(Clicks=["0", "0", "0"])
    rows, avail = engine.compute_file("daily.csv", frame, cat, None)
    assert any(a["metric_key"] == "ctc" and a["status"] == "zero_denominator" for a in avail)
    assert not any(r["metric_key"] == "ctc" and r["dimension_key"] == "all" for r in rows)


def test_a_missing_breakdown_is_default_all_and_a_present_one_gives_groups(cat):
    rows, _ = engine.compute_file("daily.csv", daily_frame(), cat, None)
    assert {r["dimension_key"] for r in rows if r["metric_key"] == "ctr"} == {"all", "line_item"}
    groups = [r for r in rows if r["metric_key"] == "ctr" and r["dimension_key"] == "line_item"]
    assert {g["dimension_value"] for g in groups} == {"L1", "L2"}
    assert all(not g["is_default_all"] for g in groups)
    age_rows = [r for r in rows if r["dimension_key"] == "age"]
    assert age_rows == []  # the daily file has no age column: nothing is invented


def test_groups_beyond_the_stored_limit_are_summed_into_other(cat):
    small = copy.deepcopy(cat)
    small["limits"]["groups_stored_per_dimension"] = 1
    rows, _ = engine.compute_file("daily.csv", daily_frame(), small, None)
    others = [r for r in rows if r["metric_key"] == "ctr" and r["dimension_value"] == "other"]
    assert len(others) == 1 and others[0]["row_count"] == 1


def test_unique_reach_uses_the_latest_value_per_line_item(cat):
    frame = pd.DataFrame({"Date": ["2026-11-15", "2026-11-16", "2026-11-16"],
                          "Line Item ID": ["L1", "L1", "L2"],
                          "Unique Reach: Impression Reach": ["100", "150", "40"]})
    rows, _ = engine.compute_file("reach.csv", frame, cat, "awareness")
    reach = next(r for r in rows if r["metric_key"] == "unique_reach")
    assert reach["metric_value"] == 190  # 150 for L1 (latest) + 40 for L2


def test_llm_view_prefers_the_highest_priority_file_for_each_total(cat):
    rows_a, avail_a = engine.compute_file("daily.csv", daily_frame(), cat, "awareness")
    other = pd.DataFrame({"Country": ["US"], "Impressions": ["9000"], "Clicks": ["90"], "Revenue (Adv Currency)": ["900"]})
    rows_b, avail_b = engine.compute_file("geo.csv", other, cat, "awareness")
    table = engine.build_table("kpt-test", {"daily.csv": {"df": daily_frame()}, "geo.csv": {"df": other}}, cat,
                               "awareness")
    totals = [r for r in table["rows"] if r["metric_key"] == "ctr" and r["dimension_key"] == "all"]
    assert len(totals) == 2 and sum(1 for r in totals if r["in_llm_view"]) == 1
    chosen = next(r for r in totals if r["in_llm_view"])
    assert chosen["file_name"] == "daily.csv"  # daily_line_item outranks geography in role_priority
    view = table["view"]
    assert view["objective"] == "awareness" and "vcpm" in view["suggested_metrics"]
    assert view["columns"][0] == "kpi_row_id" and len(view["rows"]) >= 1
    assert all(row[0].startswith("kpt-test-") for row in view["rows"])


def test_a_catalogue_that_names_an_unknown_field_is_rejected(cat):
    bad = copy.deepcopy(cat)
    bad["metrics"][0]["numerator"] = "no_such_field"
    with pytest.raises(ValueError):
        engine._validate(bad)