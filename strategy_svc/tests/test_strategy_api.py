"""Strategy API end to end through the HTTP routes: sign in and upload on the platform, runs and chat on strategy.

Uses the mock LLM, the simplified DS01 brief and the DS02 brief of the CH031 pack. Skipped when the pack is not present. The DS01 run is made once per module
(fixture ds01_run) and the tests below share it, in file order: the plan, then the chat change, then the export gate.
"""
import io

import openpyxl
import pytest
from fastapi.testclient import TestClient

from platform_svc.main import app as platform_app
from strategy_svc.main import app as strategy_app

from api_helpers import DS01_BRIEF, DS01_CASE, DS02_BRIEF, DS02_CASE, sign_in, start_run, upload_brief, wait_for_run

pytestmark = pytest.mark.skipif(not DS01_BRIEF.exists(), reason="CH031 demo pack is not present")

STAGES = ["uploading", "extracting_text", "loading_context", "calling_llm", "parsing_llm_output", "validating",
          "saved"]


@pytest.fixture(scope="module")
def platform_client():
    return TestClient(platform_app)


@pytest.fixture(scope="module")
def strategy_client():
    return TestClient(strategy_app)


@pytest.fixture(scope="module")
def planner(platform_client):
    return sign_in(platform_client, "nike.planner", "SEED_PASSWORD_NIKE_PLANNER")


@pytest.fixture(scope="module")
def ds01_run(platform_client, strategy_client, planner):
    upload_id = upload_brief(platform_client, planner, DS01_BRIEF, DS01_CASE)
    run_id = start_run(strategy_client, planner, upload_id, DS01_CASE)
    return run_id, wait_for_run(strategy_client, planner, run_id)


def test_health_reports_the_strategy_service(strategy_client):
    body = strategy_client.get("/health").json()
    assert body["service"] == "strategy_svc"
    assert body["status"] == "ok"


def test_full_run_on_ds01_succeeds(strategy_client, planner, ds01_run):
    run_id, final = ds01_run
    assert final["status"] == "succeeded", final
    assert [s["name"] for s in final["stages"]] == STAGES
    assert all(s["status"] == "done" for s in final["stages"])

    plan = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    assert plan["schema_version"] == "strategy_plan.v2"
    assert plan["plan_meta"]["version"] == 1
    assert plan["budget"]["total"] == 235300 and plan["budget"]["source_cell"] == "IO Summary!B15"
    assert plan["budget"]["within_budget"] is True
    assert round(sum(c["amount"] for c in plan["channel_split"]), 2) == 235300
    assert len(plan["insertion_orders"]) == 9
    assert all(len(io["line_items"]) == 2 for io in plan["insertion_orders"])
    assert plan["memory"]["domains"] == ["FMCG"] and plan["memory"]["campaigns"]
    assert plan["split_journey"]["ai_initial"] == plan["split_journey"]["current"]
    for layer in ("observed", "analysed", "proposed", "justified"):
        assert plan["layers"][layer], f"layer {layer} is empty"
    facts = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/brief-facts", headers=planner).json()
    assert facts["advertiser"] == "Northwind Snacks" and facts["total_budget"] == 235300


def test_ds01_plan_carries_the_ml_timing_forecast(strategy_client, planner, ds01_run):
    """ML step ran in parallel with context loading; plan.timing keeps the projection apart from the decision."""
    run_id, final = ds01_run
    plan = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    timing = plan["timing"]
    assert timing["kind"] == "projection" and timing["ml"]["status"] == "ok"
    assert timing["ml"]["inputs"]["flight_start"] == "2026-11-15"
    assert timing["recommendation"]["source"] == "strategy_model_using_ml"
    assert plan["layers"]["observed"]["ml_timing"]["dataset_version"] == "ml_timing_history.v1"
    assert "ML timing" in next(s["message"] for s in final["stages"] if s["name"] == "loading_context")


def test_ml_tool_route_returns_four_layers_and_rejects_bad_input(strategy_client, planner):
    spec = strategy_client.get("/api/strategy/v1/ml/timing-forecast/spec", headers=planner).json()
    assert spec["tool"]["function"]["name"] == "ml_timing_forecast"
    ok = strategy_client.post("/api/strategy/v1/ml/timing-forecast", headers=planner,
                              json={"domain": "Retail", "flight_start": "2026-11-10", "flight_days": 28})
    assert ok.status_code == 200 and set(ok.json()["layers"]) == {"observed", "analysed", "proposed", "justified"}
    bad = strategy_client.post("/api/strategy/v1/ml/timing-forecast", headers=planner, json={"domain": "Retail"})
    assert bad.status_code == 422


def test_question_keeps_version_1_and_change_request_makes_version_2(strategy_client, planner, ds01_run):
    run_id, _ = ds01_run
    question = strategy_client.post(f"/api/strategy/v1/runs/{run_id}/chat", headers=planner,
                                    json={"message": "Why is programmatic the lead channel?"}).json()
    assert question["regenerated"] is False and question["plan_version"] == 1

    chat = strategy_client.post(f"/api/strategy/v1/runs/{run_id}/chat", headers=planner,
                                json={"message": "Client agreed: search 25, social 40, programmatic 35"}).json()
    assert chat["regenerated"] is True and chat["plan_version"] == 2

    v1 = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/plan?version=1", headers=planner).json()
    v2 = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    assert v2["plan_meta"]["parent_version"] == 1
    assert v2["split_journey"]["current"] == {"search": 25, "social": 40, "programmatic": 35}
    assert v2["split_journey"]["ai_initial"] == v1["split_journey"]["current"]
    assert v2["split_journey"]["client"] == v1["split_journey"]["client"]
    assert round(sum(c["amount"] for c in v2["channel_split"]), 2) == 235300
    versions = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/versions", headers=planner).json()["items"]
    assert [v["version"] for v in versions] == [1, 2]


def test_export_is_gated_until_approval_then_has_n_plus_2_sheets(strategy_client, planner, ds01_run):
    run_id, _ = ds01_run
    assert strategy_client.get(f"/api/strategy/v1/runs/{run_id}/export", headers=planner).status_code == 409
    preview = strategy_client.post(f"/api/strategy/v1/runs/{run_id}/approval/preview", headers=planner).json()
    assert preview["plan_version"] == 2 and preview["highlights"]
    approved = strategy_client.post(f"/api/strategy/v1/runs/{run_id}/approval", headers=planner,
                                    json={"plan_version": 2, "decision": "approve"})
    assert approved.status_code == 201, approved.text
    export = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/export", headers=planner)
    assert export.status_code == 200
    book = openpyxl.load_workbook(io.BytesIO(export.content))
    assert book.sheetnames == ["IO Summary", "Insertion Orders", "Line Items", "Guardrails",
                               "AI Insertion Order Matrix", "AI Line Items"]


def test_full_run_on_ds02_succeeds_with_the_beauty_memory(platform_client, strategy_client, planner):
    upload_id = upload_brief(platform_client, planner, DS02_BRIEF, DS02_CASE)
    run_id = start_run(strategy_client, planner, upload_id, DS02_CASE)
    final = wait_for_run(strategy_client, planner, run_id)
    assert final["status"] == "succeeded", final
    plan = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    assert plan["budget"]["currency"] == "GBP"
    assert plan["memory"]["domains"] == ["Beauty"]
    assert round(sum(c["amount"] for c in plan["channel_split"]), 2) == plan["budget"]["total"]
    assert max(plan["channel_split"], key=lambda c: c["share_pct"])["role"] == "lead"


def test_unknown_run_returns_the_error_envelope(strategy_client, planner):
    r = strategy_client.get("/api/strategy/v1/runs/run_missing", headers=planner)
    assert r.status_code == 404
    body = r.json()["error"]
    assert body["code"] == "NOT_FOUND"
    assert {"code", "message", "request_id"} <= set(body)
