"""API flow on the real app objects: platform login and upload, optimization run to succeeded, summary row, pivots,
chat change request (version 2), approval and Excel export, and environment scoping.

Both apps share the temporary database set up in conftest.py. The tests skip cleanly when the CH031 pack is missing.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from optimization_svc.main import app as optimization_app
from platform_svc.main import app as platform_app

PLATFORM = "/api/platform/v1"
OPT = "/api/optimization/v1"
DS01_FILE = "DS01_NorthwindSnacks_US_Awareness/01_DV360_Standard_Daily_LineItem.csv"
DS02_FILE = "DS02_LumoraSkincare_UK_Conversion/01_DV360_Standard_Daily_LineItem.csv"
DS01_USE_CASE = "optimization_ds01_northwind_us_awareness"
DS02_USE_CASE = "optimization_ds02_lumora_uk_conversion"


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


def upload(platform: TestClient, headers: dict, pack_root: Path, relative: str, use_case: str) -> str:
    with open(pack_root / relative, "rb") as handle:
        response = platform.post(f"{PLATFORM}/uploads", headers=headers,
                                 files={"file": (Path(relative).name, handle, "text/csv")},
                                 data={"use_case_id": use_case})
    assert response.status_code == 201, response.text
    return response.json()["upload_id"]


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
def ds01(clients, planner, pack_root) -> dict:
    platform, optimization = clients
    upload_id = upload(platform, planner, pack_root, DS01_FILE, DS01_USE_CASE)
    run_id = start_run(optimization, planner, upload_id, DS01_USE_CASE)
    return {"run_id": run_id, "run": wait_for_terminal(optimization, planner, run_id)}


def test_ds01_run_succeeds_with_all_stages_done(ds01):
    run = ds01["run"]
    assert run["status"] == "succeeded", run.get("error")
    assert [s["name"] for s in run["stages"]] == ["uploading", "extracting_data", "building_pivots", "analysing",
                                                  "calling_llm", "parsing_llm_output", "validating", "saved"]
    assert all(s["status"] == "done" for s in run["stages"])
    assert run["current_version"] == 1
    assert run["provider"]["name"] == "mock"


def test_analysis_summary_row_is_stored_for_the_run(clients, planner, ds01):
    _, optimization = clients
    response = optimization.get(f"{OPT}/runs/{ds01['run_id']}/analysis-summary", headers=planner)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["run_id"] == ds01["run_id"]
    assert body["analysis_start"] == "2026-11-15"
    assert body["analysis_end"] == "2026-11-24"
    assert body["analysis_days"] == 10
    assert body["horizon_days"] == 15
    assert body["line_item_count"] == 4
    assert body["quadrant_counts"] == {"Q1": 4, "Q2": 0, "Q3": 0, "Q4": 0, "not_classified": 0}
    assert body["campaign_remaining"] == pytest.approx(158739.82, abs=0.005)
    assert body["tracking_break_count"] == 0
    assert body["created_at"]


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
    pivots = optimization.get(f"{OPT}/runs/{ds01['run_id']}/pivots", headers=target)
    assert pivots.status_code == 404


def test_pivots_endpoint_lists_the_three_pivots(clients, planner, ds01):
    _, optimization = clients
    response = optimization.get(f"{OPT}/runs/{ds01['run_id']}/pivots", headers=planner)
    assert response.status_code == 200
    items = response.json()["items"]
    assert [i["name"] for i in items] == ["pivot_line_item", "pivot_day", "pivot_channel"]
    assert [i["row_count"] for i in items] == [4, 10, 4]


def test_plan_version_one_is_within_budget_and_has_four_actions(clients, planner, ds01):
    _, optimization = clients
    plan = optimization.get(f"{OPT}/runs/{ds01['run_id']}/plan", headers=planner).json()
    assert plan["plan_meta"]["version"] == 1
    assert plan["budget"]["within_budget"] is True
    assert len(plan["actions"]) == 4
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


def test_export_is_refused_before_approval(clients, planner, ds01):
    _, optimization = clients
    response = optimization.get(f"{OPT}/runs/{ds01['run_id']}/export", headers=planner)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "APPROVAL_REQUIRED"


def test_approval_then_excel_export(clients, planner, ds01):
    _, optimization = clients
    run_id = ds01["run_id"]
    preview = optimization.post(f"{OPT}/runs/{run_id}/approval/preview", headers=planner)
    assert preview.status_code == 200
    assert preview.json()["plan_version"] == 2
    approved = optimization.post(f"{OPT}/runs/{run_id}/approval", headers=planner,
                                 json={"plan_version": 2, "decision": "approve"})
    assert approved.status_code == 201, approved.text
    assert approved.json()["export"]["download_url"] == f"{OPT}/runs/{run_id}/export"
    export = optimization.get(f"{OPT}/runs/{run_id}/export", headers=planner)
    assert export.status_code == 200
    assert export.content[:2] == b"PK"  # an .xlsx file is a zip archive
    assert "attachment" in export.headers["content-disposition"]
    again = optimization.post(f"{OPT}/runs/{run_id}/approval", headers=planner,
                              json={"plan_version": 2, "decision": "approve"})
    assert again.status_code == 409


def test_ds02_summary_has_the_capped_horizon_and_the_viewability_warning(clients, planner, pack_root):
    platform, optimization = clients
    upload_id = upload(platform, planner, pack_root, DS02_FILE, DS02_USE_CASE)
    run_id = start_run(optimization, planner, upload_id, DS02_USE_CASE)
    run = wait_for_terminal(optimization, planner, run_id)
    assert run["status"] == "succeeded", run.get("error")
    summary = optimization.get(f"{OPT}/runs/{run_id}/analysis-summary", headers=planner).json()
    assert summary["analysis_days"] == 15
    assert summary["analysis_end"] == "2026-11-29"
    assert summary["horizon_days"] == 10
    assert summary["quadrant_counts"]["Q2"] == 4
    plan = optimization.get(f"{OPT}/runs/{run_id}/plan", headers=planner).json()
    assert any("Viewability (minimum) failed: observed 0.6938" in w for w in plan["validation"]["warnings"])
