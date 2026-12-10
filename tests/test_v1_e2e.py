"""End-to-end checks for the V1 demo flows (doc/architecture/12 sections 7, 8, 9, 11, 14).

Uses the mock LLM and the CH031 demo pack (DS01 and DS02). Each run is polled until it finishes.
"""
import io
import time
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from platform_svc.common.settings import PROJECT_ROOT

PACK = PROJECT_ROOT / "doc/data/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets"
DS01_BRIEF = PACK / "DS01_NorthwindSnacks_US_Awareness/00_Media_Brief_IO.xlsx"
DS01_DAILY = PACK / "DS01_NorthwindSnacks_US_Awareness/01_DV360_Standard_Daily_LineItem.csv"
DS02_BRIEF = PACK / "DS02_LumoraSkincare_UK_Conversion/00_Media_Brief_IO.xlsx"
DS02_DAILY = PACK / "DS02_LumoraSkincare_UK_Conversion/01_DV360_Standard_Daily_LineItem.csv"

pytestmark = pytest.mark.skipif(not DS01_BRIEF.exists(), reason="CH031 demo pack is not present")


class Containers:
    """Sends each request to the container that owns its path, the same way the Vite proxy does on localhost."""

    def __init__(self):
        from platform_svc.main import app as platform_app
        from strategy_svc.main import app as strategy_app
        from optimization_svc.main import app as optimization_app
        self.routes = {
            "/api/platform": TestClient(platform_app),
            "/api/strategy": TestClient(strategy_app),
            "/api/optimization": TestClient(optimization_app),
        }

    def _pick(self, url):
        for prefix, client in self.routes.items():
            if url.startswith(prefix):
                return client
        raise AssertionError(f"no container owns {url}")

    def get(self, url, **kwargs):
        return self._pick(url).get(url, **kwargs)

    def post(self, url, **kwargs):
        return self._pick(url).post(url, **kwargs)


@pytest.fixture(scope="module")
def client():
    return Containers()


def _login(client, username, password):
    r = client.post("/api/platform/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def planner(client):
    return _login(client, "nike.planner", "test-nike-planner-1")


@pytest.fixture(scope="module")
def nike_admin(client):
    return _login(client, "nike.admin", "test-nike-admin-pw-1")


@pytest.fixture(scope="module")
def target_planner(client):
    return _login(client, "target.planner", "test-target-planner-1")


def _upload(client, headers, path: Path, use_case_id: str):
    with path.open("rb") as handle:
        return client.post("/api/platform/v1/uploads", headers=headers,
                           files={"file": (path.name, handle, "application/octet-stream")},
                           data={"use_case_id": use_case_id})


def _poll(client, headers, service: str, run_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/{service}/v1/runs/{run_id}", headers=headers).json()
        if run["status"] in ("succeeded", "needs_review", "failed"):
            return run
        time.sleep(0.2)
    raise AssertionError(f"run {run_id} did not finish: {run}")


def test_login_and_environment_scope(client, planner, nike_admin):
    me = client.get("/api/platform/v1/me", headers=planner).json()
    assert me["role"] == "end_user" and me["active_environment_id"] == "nike"
    envs = client.get("/api/platform/v1/environments", headers=planner).json()["items"]
    assert [e["environment_id"] for e in envs] == ["nike"]
    # An end user cannot switch environments.
    r = client.post("/api/platform/v1/session/environment", headers=planner, json={"environment_id": "target"})
    assert r.status_code == 403
    # A client admin cannot see or switch to another client.
    r = client.post("/api/platform/v1/session/environment", headers=nike_admin, json={"environment_id": "target"})
    assert r.status_code == 403
    r = client.get("/api/platform/v1/auth/login", headers=planner)
    assert r.status_code == 405 or r.status_code == 404


def test_login_rejects_wrong_password(client):
    r = client.post("/api/platform/v1/auth/login", json={"username": "nike.planner", "password": "wrong-password-x"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_strategy_flow_ds01_to_excel(client, planner):
    cases = client.get("/api/platform/v1/use-cases", headers=planner).json()["items"]
    case = next(c for c in cases if c["use_case_id"] == "strategy_ds01_northwind_us_awareness")
    up = _upload(client, planner, DS01_BRIEF, case["use_case_id"])
    assert up.status_code == 201, up.text
    upload = up.json()
    assert upload["pii_status"] == "clean" and upload["storage_uri"].startswith(("local://", "s3://"))

    run = client.post("/api/strategy/v1/runs", headers=planner,
                      json={"upload_id": upload["upload_id"], "use_case_id": case["use_case_id"]})
    assert run.status_code == 202, run.text
    run_id = run.json()["run_id"]
    final = _poll(client, planner, "strategy", run_id)
    assert final["status"] == "succeeded", final
    assert [s["name"] for s in final["stages"]][:3] == ["uploading", "extracting_text", "calling_llm"]
    assert all(s["status"] == "done" for s in final["stages"])

    plan = client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    assert plan["use_case"] == "strategy" and plan["plan_meta"]["version"] == 1
    assert plan["budget"]["total"] == 235300
    assert plan["budget"]["within_budget"] is True
    split_amounts = sum(c["amount"] for c in plan["channel_split"])
    assert abs(split_amounts - 235300) < 0.5
    assert abs(sum(c["share_pct"] for c in plan["channel_split"]) - 100) < 0.1
    io_total = sum(io["budget"] for io in plan["insertion_orders"])
    assert abs(io_total - 235300) < 0.5
    assert plan["campaign"]["advertiser"] == "Northwind Snacks"
    for layer in ("observed", "analysed", "proposed", "justified"):
        assert plan["layers"][layer], f"layer {layer} is empty"
    assert plan["layers"]["analysed"]["calculations"][1]["value"] == 0  # reconciliation difference

    # Question: no new version.
    chat = client.post(f"/api/strategy/v1/runs/{run_id}/chat", headers=planner,
                       json={"message": "What is the programmatic share and why?"}).json()
    assert chat["regenerated"] is False and chat["plan_version"] == 1
    assert set(chat["layers"]) == {"observed", "analysed", "proposed", "justified"}

    # Change request: new version, total unchanged.
    chat = client.post(f"/api/strategy/v1/runs/{run_id}/chat", headers=planner,
                       json={"message": "Shift 5 points from social to search"}).json()
    assert chat["regenerated"] is True and chat["plan_version"] == 2
    v2 = client.get(f"/api/strategy/v1/runs/{run_id}/plan", headers=planner).json()
    assert v2["plan_meta"]["parent_version"] == 1
    assert abs(sum(c["amount"] for c in v2["channel_split"]) - 235300) < 0.5
    versions = client.get(f"/api/strategy/v1/runs/{run_id}/versions", headers=planner).json()["items"]
    assert [v["version"] for v in versions] == [1, 2]

    # Approval: stale version refused, latest version approved, export gated before approval.
    assert client.get(f"/api/strategy/v1/runs/{run_id}/export", headers=planner).status_code == 409
    stale = client.post(f"/api/strategy/v1/runs/{run_id}/approval", headers=planner,
                        json={"plan_version": 1, "decision": "approve"})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "STALE_PLAN_VERSION"
    preview = client.post(f"/api/strategy/v1/runs/{run_id}/approval/preview", headers=planner).json()
    assert preview["plan_version"] == 2 and preview["highlights"]
    approved = client.post(f"/api/strategy/v1/runs/{run_id}/approval", headers=planner,
                           json={"plan_version": 2, "decision": "approve"})
    assert approved.status_code == 201, approved.text
    export = client.get(f"/api/strategy/v1/runs/{run_id}/export", headers=planner)
    assert export.status_code == 200 and export.content[:2] == b"PK"
    book = openpyxl.load_workbook(io.BytesIO(export.content))
    assert {"Summary", "Channel split", "Insertion orders", "Line items", "Guardrails", "Projections",
            "Four layers", "Approval"} <= set(book.sheetnames)
    assert client.post(f"/api/strategy/v1/runs/{run_id}/approval", headers=planner,
                       json={"plan_version": 2, "decision": "approve"}).status_code == 409

    feedback = client.post("/api/platform/v1/feedback", headers=planner,
                           json={"run_id": run_id, "rating": 4, "comment": "good split"})
    assert feedback.status_code == 201


def test_pii_upload_is_blocked_and_audited(client, planner, nike_admin):
    csv_bytes = b"Name,Email,Impressions\nAnna,anna.example@mail.com,100\n"
    r = client.post("/api/platform/v1/uploads", headers=planner,
                    files={"file": ("contacts.csv", csv_bytes, "text/csv")},
                    data={"use_case_id": "optimization_ds01_northwind_us_awareness"})
    assert r.status_code == 422, r.text
    body = r.json()["error"]
    assert body["code"] == "PII_BLOCKED" and "Email" in body["details"]["columns"]
    gov = client.get("/api/platform/v1/admin/governance", headers=nike_admin).json()
    assert any(e["action"] == "pii_blocked" for e in gov["audit_events"])


def test_answer_key_path_is_rejected(client, planner):
    r = client.post("/api/platform/v1/uploads", headers=planner,
                    files={"file": ("_answer_key/daily_line_item_truth.csv", b"a,b\n1,2\n", "text/csv")},
                    data={"use_case_id": "optimization_ds01_northwind_us_awareness"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "ANSWER_KEY_FILE_REJECTED"


def test_optimization_flow_ds01(client, planner):
    with DS01_DAILY.open("rb") as handle:
        up = client.post("/api/platform/v1/uploads", headers=planner,
                         files={"file": (DS01_DAILY.name, handle, "text/csv")},
                         data={"use_case_id": "optimization_ds01_northwind_us_awareness"})
    assert up.status_code == 201, up.text
    upload_id = up.json()["upload_id"]
    run = client.post("/api/optimization/v1/runs", headers=planner,
                      json={"upload_id": upload_id, "use_case_id": "optimization_ds01_northwind_us_awareness",
                            "window_days": 15, "horizon_days": 15})
    assert run.status_code == 202, run.text
    run_id = run.json()["run_id"]
    final = _poll(client, planner, "optimization", run_id)
    assert final["status"] == "succeeded", final
    names = [s["name"] for s in final["stages"]]
    assert names == ["uploading", "extracting_data", "building_pivots", "analysing", "calling_llm",
                     "parsing_llm_output", "validating", "saved"]

    pivots = client.get(f"/api/optimization/v1/runs/{run_id}/pivots", headers=planner).json()["items"]
    assert {p["name"] for p in pivots} == {"pivot_line_item", "pivot_day", "pivot_channel"}

    plan = client.get(f"/api/optimization/v1/runs/{run_id}/plan", headers=planner).json()
    assert plan["use_case"] == "optimization" and plan["channel_split"] is None
    assert len(plan["diagnosis"]) == 4
    for action in plan["actions"]:
        assert abs(action["change_pct"]) <= 20.0 + 0.01
        if any(d["tracking_break"] for d in plan["diagnosis"] if d["line_item_id"] == action["line_item_id"]):
            assert action["action_type"] != "shift_budget"
    assert plan["budget"]["allocated"] <= plan["budget"]["total"]
    assert plan["optimization_window"]["analysis_days"] == 10  # DS01 file holds 10 days
    for d in plan["diagnosis"]:
        assert d["quadrant"] in ("Q1", "Q2", "Q3", "Q4", "not_classified")

    chat = client.post(f"/api/optimization/v1/runs/{run_id}/chat", headers=planner,
                       json={"message": "Reduce the shift by 5%"}).json()
    assert chat["regenerated"] is True and chat["plan_version"] == 2

    preview = client.post(f"/api/optimization/v1/runs/{run_id}/approval/preview", headers=planner).json()
    assert preview["plan_version"] == 2
    approved = client.post(f"/api/optimization/v1/runs/{run_id}/approval", headers=planner,
                           json={"plan_version": 2, "decision": "approve"})
    assert approved.status_code == 201, approved.text
    export = client.get(f"/api/optimization/v1/runs/{run_id}/export", headers=planner)
    assert export.status_code == 200 and export.content[:2] == b"PK"


def test_cross_environment_runs_are_hidden(client, planner, target_planner):
    cases = client.get("/api/platform/v1/use-cases", headers=planner).json()["items"]
    case = next(c for c in cases if c["service"] == "strategy")
    upload_id = _upload(client, planner, DS01_BRIEF, case["use_case_id"]).json()["upload_id"]
    run_id = client.post("/api/strategy/v1/runs", headers=planner,
                         json={"upload_id": upload_id, "use_case_id": case["use_case_id"]}).json()["run_id"]
    r = client.get(f"/api/strategy/v1/runs/{run_id}", headers=target_planner)
    assert r.status_code == 404
    up = client.post("/api/platform/v1/uploads", headers=target_planner, data={"use_case_id": case["use_case_id"]},
                     files={"file": (DS01_BRIEF.name, DS01_BRIEF.read_bytes(), "application/octet-stream")})
    assert up.status_code == 201 or up.status_code == 404


def test_admin_switch_and_admin_panel(client):
    admin = _login(client, "admin", "test-admin-password-1")
    envs = client.get("/api/platform/v1/environments", headers=admin).json()["items"]
    assert {e["environment_id"] for e in envs} == {"nike", "target"}
    assert client.post("/api/platform/v1/session/environment", headers=admin,
                       json={"environment_id": "target"}).status_code == 200
    analytics = client.get("/api/platform/v1/admin/analytics", headers=admin).json()
    assert analytics["environment_id"] == "target"
    assert client.post("/api/platform/v1/session/environment", headers=admin,
                       json={"environment_id": "nike"}).status_code == 200
    analytics = client.get("/api/platform/v1/admin/analytics", headers=admin).json()
    assert analytics["runs"]["total"] >= 2 and analytics["approvals"]["total"] >= 1
    ai_ops = client.get("/api/platform/v1/admin/ai-ops", headers=admin).json()
    assert ai_ops["items"] and all(i["provider_name"] == "mock" for i in ai_ops["items"])
    governance = client.get("/api/platform/v1/admin/governance", headers=admin).json()
    actions = {e["action"] for e in governance["audit_events"]}
    assert {"plan_approved", "export_created", "upload_stored", "chat_turn"} <= actions
    users = client.get("/api/platform/v1/admin/users", headers=admin).json()["items"]
    assert {u["username"] for u in users} >= {"admin", "nike.planner", "target.planner"}


def test_end_user_cannot_open_admin(client, planner):
    assert client.get("/api/platform/v1/admin/analytics", headers=planner).status_code == 403


def test_error_envelope_shape(client):
    r = client.get("/api/strategy/v1/runs/run_missing", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    body = r.json()["error"]
    assert {"code", "message", "request_id"} <= set(body)
    assert r.headers.get("X-Request-Id")
