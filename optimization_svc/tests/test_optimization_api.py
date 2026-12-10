"""API flow on the real app objects, campaign-folder input (doc/data/optimization_campaign_folder_v1.md).

Covers: folder list and selection (PII exclusion), a run to succeeded with the new stages, the KPI table, insertion
orders and line items in the plan, chat change request (version 2), approval, the Excel export (insertion orders and
line items first), the trace links, and environment scoping. The tests skip cleanly when the campaign folders are not
on this machine (conftest.py: CAMPAIGN_FOLDERS_ROOT).
"""
from __future__ import annotations

import io
import os
import time
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from optimization_svc.main import app as optimization_app
from platform_svc.common.db import fetch_all, get_engine
from platform_svc.common.settings import get_settings
from platform_svc.main import app as platform_app

PLATFORM = "/api/platform/v1"
OPT = "/api/optimization/v1"
DS01_USE_CASE = "optimization_ds01_northwind_us_awareness"
DS02_USE_CASE = "optimization_ds02_lumora_uk_conversion"
DS01_CHANGE_HISTORY = "12_DV360_Change_History.csv"


@pytest.fixture(scope="module")
def clients(pack_root):
    platform = TestClient(platform_app)
    with TestClient(optimization_app) as optimization:
        yield platform, optimization


def sign_in(platform: TestClient, username: str, password_env: str) -> dict:
    response = platform.post(f"{PLATFORM}/auth/login",
                             json={"username": username, "password": os.environ[password_env]})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def select(optimization: TestClient, headers: dict, folder_id: str) -> dict:
    response = optimization.post(f"{OPT}/campaign-folders/{folder_id}/select", headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def start_run(optimization: TestClient, headers: dict, upload_id: str, use_case: str) -> str:
    response = optimization.post(f"{OPT}/runs", headers=headers, json={"upload_id": upload_id, "use_case_id": use_case})
    assert response.status_code == 202, response.text
    return response.json()["run_id"]


def wait_for_terminal(optimization: TestClient, headers: dict, run_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = optimization.get(f"{OPT}/runs/{run_id}", headers=headers).json()
        if body["status"] not in ("queued", "running"):
            return body
        time.sleep(0.2)
    pytest.fail(f"run {run_id} did not reach a terminal status in {timeout:g} seconds")


@pytest.fixture(scope="module")
def planner(clients) -> dict:
    return sign_in(clients[0], "nike.planner", "SEED_PASSWORD_NIKE_PLANNER")


@pytest.fixture(scope="module")
def ds01(clients, planner) -> dict:
    platform, optimization = clients
    chosen = select(optimization, planner, "DS01")
    run_id = start_run(optimization, planner, chosen["upload_id"], DS01_USE_CASE)
    return {"run_id": run_id, "run": wait_for_terminal(optimization, planner, run_id), "selected": chosen}


def test_folder_list_offers_every_campaign_folder_for_the_environment(clients, planner):
    _, optimization = clients
    items = optimization.get(f"{OPT}/campaign-folders", headers=planner).json()["items"]
    assert len(items) == 30
    assert {i["folder_id"] for i in items} >= {"DS01", "DS02"}
    assert all(i["brief_file"] == "00_Media_Brief_IO.xlsx" for i in items)


def test_selection_excludes_the_file_with_personal_data_and_keeps_the_folder(clients, planner, ds01):
    selected = ds01["selected"]
    assert selected["pii_status"] == "files_excluded"
    assert selected["excluded_files"] == [DS01_CHANGE_HISTORY]
    assert selected["objective"] == "awareness"
    assert len(selected["manifest_sha256"]) == 64


def test_ds01_run_succeeds_with_all_stages_done(ds01):
    run = ds01["run"]
    assert run["status"] == "succeeded", run.get("error")
    assert [s["name"] for s in run["stages"]] == ["uploading", "extracting_data", "building_pivots", "analysing",
                                                  "building_kpis", "calling_llm", "parsing_llm_output",
                                                  "validating", "saved"]
    assert all(s["status"] == "done" for s in run["stages"])
    assert run["current_version"] == 1
    assert run["provider"]["name"] == "mock"


def test_analysis_summary_row_is_stored_for_the_run(clients, planner, ds01):
    _, optimization = clients
    response = optimization.get(f"{OPT}/runs/{ds01['run_id']}/analysis-summary", headers=planner)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["analysis_start"] == "2026-11-15"
    assert body["analysis_end"] == "2026-11-24"
    assert body["analysis_days"] == 10
    assert body["horizon_days"] == 15
    assert body["line_item_count"] == 4
    assert body["quadrant_counts"] == {"Q1": 4, "Q2": 0, "Q3": 0, "Q4": 0, "not_classified": 0}
    assert body["campaign_remaining"] == pytest.approx(158739.82, abs=0.005)
    assert body["tracking_break_count"] == 0


def test_analysis_summary_is_404_for_an_unknown_run(clients, planner):
    _, optimization = clients
    response = optimization.get(f"{OPT}/runs/run_doesnotexist/analysis-summary", headers=planner)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_analysis_summary_is_limited_to_the_active_environment(clients, ds01):
    platform, optimization = clients
    target = sign_in(platform, "target.planner", "SEED_PASSWORD_TARGET_PLANNER")
    response = optimization.get(f"{OPT}/runs/{ds01['run_id']}/analysis-summary", headers=target)
    assert response.status_code == 404
    assert optimization.get(f"{OPT}/runs/{ds01['run_id']}/pivots", headers=target).status_code == 404


def test_pivots_endpoint_lists_the_three_pivots(clients, planner, ds01):
    _, optimization = clients
    items = optimization.get(f"{OPT}/runs/{ds01['run_id']}/pivots", headers=planner).json()["items"]
    assert [i["name"] for i in items] == ["pivot_line_item", "pivot_day", "pivot_channel"]
    assert [i["row_count"] for i in items] == [4, 10, 4]


def test_kpi_table_has_brute_force_rows_and_availability(ds01):
    rows = fetch_all(get_engine(get_settings()),
                     "SELECT metric_key, dimension_key, is_default_all, in_llm_view FROM optimization_kpi_rows "
                     "WHERE run_id = :r", {"r": ds01["run_id"]})
    computed = {r["metric_key"] for r in rows if r["is_default_all"]}
    assert {"ctr", "cpm", "vcpm", "viewability_rate", "cpa", "video_completion_rate"} <= computed
    assert any(r["dimension_key"] == "age" for r in rows)  # Age_Gender file has an age breakdown
    assert any(r["in_llm_view"] for r in rows)
    missing = fetch_all(get_engine(get_settings()),
                        "SELECT metric_key FROM optimization_metric_availability WHERE run_id = :r "
                        "AND status = 'missing_columns'", {"r": ds01["run_id"]})
    assert missing  # some metrics cannot be computed from DS01 files and are reported, not guessed


def test_plan_version_one_has_insertion_orders_and_line_items(clients, planner, ds01):
    _, optimization = clients
    plan = optimization.get(f"{OPT}/runs/{ds01['run_id']}/plan", headers=planner).json()
    assert plan["plan_meta"]["version"] == 1
    assert plan["budget"]["within_budget"] is True
    assert len(plan["actions"]) == 4
    ios = plan["insertion_orders"]
    assert ios and sum(len(io["line_items"]) for io in ios) == 4
    assert round(sum(io["budget"] for io in ios), 2) == pytest.approx(plan["budget"]["allocated"], abs=0.5)
    assert all(a["approval_required"] is True for a in plan["actions"])


def test_chat_change_request_gives_version_two(clients, planner, ds01):
    _, optimization = clients
    run_id = ds01["run_id"]
    response = optimization.post(f"{OPT}/runs/{run_id}/chat", headers=planner,
                                 json={"message": "reduce shift by 5%"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["regenerated"] is True
    assert body["plan_version"] == 2
    plan = optimization.get(f"{OPT}/runs/{run_id}/plan", headers=planner, params={"version": 2}).json()
    assert plan["plan_meta"]["parent_version"] == 1
    assert plan["plan_meta"]["change_request"] == "reduce shift by 5%"
    assert plan["insertion_orders"]


def test_export_is_refused_before_approval(clients, planner, ds01):
    _, optimization = clients
    response = optimization.get(f"{OPT}/runs/{ds01['run_id']}/export", headers=planner)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "APPROVAL_REQUIRED"


def test_approval_then_excel_export_starts_with_insertion_orders(clients, planner, ds01):
    _, optimization = clients
    run_id = ds01["run_id"]
    preview = optimization.post(f"{OPT}/runs/{run_id}/approval/preview", headers=planner)
    assert preview.status_code == 200
    assert preview.json()["plan_version"] == 2
    approved = optimization.post(f"{OPT}/runs/{run_id}/approval", headers=planner,
                                 json={"plan_version": 2, "decision": "approve"})
    assert approved.status_code == 201, approved.text
    export = optimization.get(f"{OPT}/runs/{run_id}/export", headers=planner)
    assert export.status_code == 200
    assert export.content[:2] == b"PK"  # an .xlsx file is a zip archive
    workbook = openpyxl.load_workbook(io.BytesIO(export.content), read_only=True)
    assert workbook.sheetnames[:2] == ["Insertion orders", "Line items"]
    again = optimization.post(f"{OPT}/runs/{run_id}/approval", headers=planner,
                              json={"plan_version": 2, "decision": "approve"})
    assert again.status_code == 409


def test_trace_links_connect_the_run_from_upload_to_approval(ds01):
    rows = fetch_all(get_engine(get_settings()),
                     "SELECT DISTINCT relation FROM trace_links WHERE run_id = :r", {"r": ds01["run_id"]})
    relations = {r["relation"] for r in rows}
    assert {"uses_input", "selected_input", "contains_file", "derived_from", "input_to_llm", "produced_by",
            "replied_to", "replied_with", "answered_by", "created_version", "approved_as", "exported_as"} <= relations


def test_ds02_summary_has_the_viewability_warning(clients, planner):
    _, optimization = clients
    chosen = select(optimization, planner, "DS02")
    run_id = start_run(optimization, planner, chosen["upload_id"], DS02_USE_CASE)
    run = wait_for_terminal(optimization, planner, run_id)
    assert run["status"] == "succeeded", run.get("error")
    summary = optimization.get(f"{OPT}/runs/{run_id}/analysis-summary", headers=planner).json()
    assert summary["analysis_days"] == 15
    assert summary["analysis_end"] == "2026-11-29"
    plan = optimization.get(f"{OPT}/runs/{run_id}/plan", headers=planner).json()
    assert any("Viewability (minimum) failed" in w for w in plan["validation"]["warnings"])