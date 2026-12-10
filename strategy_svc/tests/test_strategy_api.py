"""Strategy API end to end through the HTTP routes: sign in and upload on the platform, runs and chat on strategy.

Uses the mock LLM and the CH031 demo pack. Skipped when the pack is not present. The DS01 run is made once per module
(fixture ds01_run) and the tests below share it, in file order: the plan, then the chat change, then the export gate.
"""
import pytest
from fastapi.testclient import TestClient

from platform_svc.main import app as platform_app
from strategy_svc.main import app as strategy_app

from api_helpers import (DS01_BRIEF, DS01_CASE, DS02_BRIEF, DS02_CASE, load_fixture, sign_in, start_run,
                         upload_brief, wait_for_run)

pytestmark = pytest.mark.skipif(not DS01_BRIEF.exists(), reason="CH031 demo pack is not present")

STAGES = ["uploading", "extracting_text", "calling_llm", "parsing_llm_output", "validating", "saved"]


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
    want = load_fixture("ds01_strategy_expected.json")
    assert plan["use_case"] == "strategy"
    assert plan["plan_meta"]["version"] == 1
    assert plan["budget"]["total"] == want["brief"]["total_budget"]
    assert plan["budget"]["within_budget"] is True
    assert round(sum(c["amount"] for c in plan["channel_split"]), 2) == want["brief"]["total_budget"]
    for channel, expected in want["channel_split"].items():
        got = next(c for c in plan["channel_split"] if c["channel"] == channel)
        assert got["amount"] == expected["amount"], channel
    for layer in ("observed", "analysed", "proposed", "justified"):
        assert plan["layers"][layer], f"layer {layer} is empty"


def test_question_keeps_version_1_and_change_request_makes_version_2(strategy_client, planner, ds01_run):
    run_id, _ = ds01_run
    question = strategy_client.post(f"/api/strategy/v1/runs/{run_id}/chat", headers=planner,
                                    json={"message": "What is the programmatic share and why?"}).json()
    assert question["regenerated"] is False and question["plan_version"] == 1

    change = load_fixture("ds01_strategy_expected.json")["change_request"]
    chat = strategy_client.post(f"/api/strategy/v1/runs/{run_id}/chat", headers=planner,
                                json={"message": change["message"]}).json()
    assert chat["regenerated"] is True
    assert chat["plan_version"] == change["expected_plan_version"]

    v2 = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    assert v2["plan_meta"]["version"] == 2
    assert v2["plan_meta"]["parent_version"] == 1
    assert round(sum(c["amount"] for c in v2["channel_split"]), 2) == change["expected_total"]
    versions = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/versions", headers=planner).json()["items"]
    assert [v["version"] for v in versions] == [1, 2]


def test_export_is_gated_until_approval(strategy_client, planner, ds01_run):
    run_id, _ = ds01_run
    assert strategy_client.get(f"/api/strategy/v1/runs/{run_id}/export", headers=planner).status_code == 409


def test_full_run_on_ds02_succeeds_with_search_as_lead(platform_client, strategy_client, planner):
    upload_id = upload_brief(platform_client, planner, DS02_BRIEF, DS02_CASE)
    run_id = start_run(strategy_client, planner, upload_id, DS02_CASE)
    final = wait_for_run(strategy_client, planner, run_id)
    assert final["status"] == "succeeded", final
    plan = strategy_client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    want = load_fixture("ds02_strategy_expected.json")
    assert plan["budget"]["currency"] == "GBP"
    assert round(sum(c["amount"] for c in plan["channel_split"]), 2) == want["brief"]["total_budget"]
    for channel, expected in want["channel_split"].items():
        got = next(c for c in plan["channel_split"] if c["channel"] == channel)
        assert got["amount"] == expected["amount"] and got["role"] == expected["role"], channel


def test_unknown_run_returns_the_error_envelope(strategy_client, planner):
    r = strategy_client.get("/api/strategy/v1/runs/run_missing", headers=planner)
    assert r.status_code == 404
    body = r.json()["error"]
    assert body["code"] == "NOT_FOUND"
    assert {"code", "message", "request_id"} <= set(body)
