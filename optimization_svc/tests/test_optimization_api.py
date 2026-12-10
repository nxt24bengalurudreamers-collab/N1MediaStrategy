"""Optimization v1 API flow on the real app objects (doc/api/optimization_v1_api.md).

Select the DS01 simplified folder -> run -> plan (analysis, verdict, reasoning, new IO and line item matrix) ->
pivots, analysis and memory endpoints -> chat question (no new version) -> chat change (version 2) -> approval
preview -> approval (one memory row added) -> export (the optimized strategy file parses as a media brief again)
-> trace links and audit events -> environment scoping.
"""
from __future__ import annotations

import io
import os
import time

import openpyxl
import pytest
from fastapi.testclient import TestClient

from optimization_svc.main import app as optimization_app
from platform_svc.common.db import fetch_all, get_engine
from platform_svc.common.settings import get_settings
from platform_svc.main import app as platform_app
from platform_svc.services.brief import parse_brief

PLATFORM = "/api/platform/v1"
OPT = "/api/optimization/v1"
DS01_USE_CASE = "optimization_ds01_northwind_us_awareness"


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


def wait_for_terminal(optimization: TestClient, headers: dict, run_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = optimization.get(f"{OPT}/runs/{run_id}", headers=headers).json()
        if body["status"] not in ("queued", "running"):
            return body
        time.sleep(0.2)
    pytest.fail(f"run {run_id} did not finish in {timeout:g} seconds")


@pytest.fixture(scope="module")
def planner(clients) -> dict:
    return sign_in(clients[0], "nike.planner", "SEED_PASSWORD_NIKE_PLANNER")


@pytest.fixture(scope="module")
def ds01(clients, planner) -> dict:
    _, optimization = clients
    chosen = optimization.post(f"{OPT}/campaign-folders/DS01/select", headers=planner)
    assert chosen.status_code == 201, chosen.text
    chosen = chosen.json()
    started = optimization.post(f"{OPT}/runs", headers=planner,
                                json={"upload_id": chosen["upload_id"], "use_case_id": DS01_USE_CASE})
    assert started.status_code == 202, started.text
    run_id = started.json()["run_id"]
    return {"run_id": run_id, "run": wait_for_terminal(optimization, planner, run_id), "selected": chosen}


def test_folder_list_offers_the_simplified_ds01_folder(clients, planner):
    items = clients[1].get(f"{OPT}/campaign-folders", headers=planner).json()["items"]
    ds01 = next(i for i in items if i["folder_id"] == "DS01")
    assert ds01["folder_name"].endswith("_simplified") and ds01["brief_file"] == "00_Media_Brief_IO.xlsx"


def test_run_succeeds_through_every_stage(ds01):
    run = ds01["run"]
    assert run["status"] == "succeeded", run.get("error")
    assert [s["name"] for s in run["stages"]] == ["uploading", "extracting_data", "building_pivots", "analysing",
                                                  "loading_context", "calling_llm", "parsing_llm_output",
                                                  "validating", "saved"]
    assert all(s["status"] == "done" for s in run["stages"])


def test_plan_has_the_four_major_blocks(clients, planner, ds01):
    plan = clients[1].get(f"{OPT}/runs/{ds01['run_id']}/plan", headers=planner).json()
    assert plan["schema_version"] == "optimization.v1"
    an = plan["analysis_to_date"]
    assert an["campaign"]["pacing_pct"] == 97.6 and an["as_of"]["days_elapsed"] == 10
    assert len(plan["analysis_summary"]["summary_lines"]) >= 4
    assert plan["verdict"]["level"] in ("very_necessary", "can_optimize", "no_need")
    assert 5 <= len(plan["reasoning"]["lines"]) <= 10
    assert plan["reasoning"]["playbook_refs"] and plan["reasoning"]["memory_refs"]
    ios = plan["proposal"]["insertion_orders"]
    assert {io["io_id"] for io in ios} == {"76947473", "33262489"}
    assert sum(len(io["line_items"]) for io in ios) == 4
    assert sum(io["new_remaining"] for io in ios) == pytest.approx(plan["budget"]["remaining"], abs=0.01)
    assert plan["budget"]["allocated"] == pytest.approx(235300.0, abs=0.01)
    assert set(plan["dimension_pivots"]) == {"creative", "device", "geography"}
    assert all(plan["layers"][k] for k in ("observed", "analysed", "proposed", "justified"))


def test_pivot_analysis_and_memory_endpoints(clients, planner, ds01):
    opt, rid = clients[1], ds01["run_id"]
    pivots = opt.get(f"{OPT}/runs/{rid}/pivots", headers=planner).json()
    assert {p["name"] for p in pivots["items"]} >= {"pivot_creative", "pivot_device", "pivot_geography"}
    analysis = opt.get(f"{OPT}/runs/{rid}/analysis", headers=planner).json()
    assert analysis["summary"]["code_signal"] == "very_necessary"
    assert analysis["summary"]["guardrail_failures"] == 1
    used = opt.get(f"{OPT}/runs/{rid}/memory", headers=planner).json()
    assert used["used"] and used["added"] == []
    library = opt.get(f"{OPT}/memory?domain=FMCG", headers=planner).json()
    assert library["count"] >= 10


def test_chat_question_keeps_the_version_and_change_makes_version_2(clients, planner, ds01):
    opt, rid = clients[1], ds01["run_id"]
    asked = opt.post(f"{OPT}/runs/{rid}/chat", headers=planner, json={"message": "Why cut the display line?"}).json()
    assert asked["regenerated"] is False and asked["plan_version"] == 1
    changed = opt.post(f"{OPT}/runs/{rid}/chat", headers=planner,
                       json={"message": "Client call: increase CTV Premium by 10% because CTV is their priority"}).json()
    assert changed["regenerated"] is True and changed["plan_version"] == 2, changed
    plan = opt.get(f"{OPT}/runs/{rid}/plan", headers=planner).json()
    assert plan["plan_meta"]["parent_version"] == 1 and plan["planner_inputs"]
    ctv = next(li for io in plan["proposal"]["insertion_orders"] for li in io["line_items"]
               if li["line_item_id"] == "509195892")
    assert ctv["change_pct"] > 0


def test_approval_adds_memory_and_exports_a_brief_compatible_file(clients, planner, ds01):
    opt, rid = clients[1], ds01["run_id"]
    preview = opt.post(f"{OPT}/runs/{rid}/approval/preview", headers=planner).json()
    assert preview["plan_version"] == 2 and preview["highlights"]
    approved = opt.post(f"{OPT}/runs/{rid}/approval", headers=planner,
                        json={"plan_version": 2, "decision": "approve", "comment": "Agreed with client on the call"})
    assert approved.status_code == 201, approved.text
    assert approved.json()["memory_id"]
    added = opt.get(f"{OPT}/runs/{rid}/memory", headers=planner).json()["added"]
    assert len(added) == 1 and added[0]["plan_version"] == 2
    export = opt.get(f"{OPT}/runs/{rid}/export", headers=planner)
    assert export.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(export.content))
    assert wb.sheetnames[:4] == ["IO Summary", "Insertion Orders", "Line Items", "Guardrails"]
    assert {"Analysis To Date", "Dimension KPIs", "Verdict & Reasoning", "Four Layers", "Approval"} <= set(wb.sheetnames)
    again = parse_brief(export.content)                                   # the next cycle can read it as a brief
    assert again["total_budget"] == pytest.approx(235300.0, abs=0.5)
    assert sum(li["budget"] for li in again["line_items"]) == pytest.approx(235300.0, abs=1.0)


def test_trace_and_audit_cover_the_run(clients, planner, ds01):
    rid = ds01["run_id"]
    links = clients[1].get(f"{OPT}/runs/{rid}/trace", headers=planner).json()["items"]
    relations = {l["relation"] for l in links}
    assert {"contains_file", "derived_from", "used_memory", "input_to_llm", "produced_by", "cites_memory",
            "approved_as", "added_memory", "exported_as"} <= relations
    engine = get_engine(get_settings())
    entity_ids = {rid} | {r["approval_id"] for r in fetch_all(engine, "SELECT approval_id FROM approvals WHERE "
                                                                     "run_id = :r", {"r": rid})} \
        | {r["memory_id"] for r in fetch_all(engine, "SELECT memory_id FROM optimization_memory WHERE run_id = :r",
                                              {"r": rid})}
    actions = {r["action"] for r in fetch_all(engine, "SELECT action, entity_id FROM audit_events")
               if r["entity_id"] in entity_ids}
    assert {"run_started", "optimization_context_loaded", "plan_generated", "plan_regenerated", "chat_turn",
            "plan_approved", "export_created", "memory_row_added"} <= actions


def test_another_environment_cannot_read_the_run(clients, ds01):
    target = sign_in(clients[0], "target.planner", "SEED_PASSWORD_TARGET_PLANNER")
    assert clients[1].get(f"{OPT}/runs/{ds01['run_id']}/plan", headers=target).status_code == 404
    assert clients[1].get(f"{OPT}/runs/{ds01['run_id']}/trace", headers=target).status_code == 404
