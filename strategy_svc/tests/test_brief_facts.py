"""The strategy_brief_facts table: the migration creates it, a run stores exactly one row, the brief-facts route reads it.

Uses the mock LLM and the CH031 demo pack. Skipped when the pack is not present.
"""
import json

import pytest
from fastapi.testclient import TestClient

from platform_svc.services.brief import parse_brief
from platform_svc.common.db import fetch_all, fetch_one, get_engine
from platform_svc.main import app as platform_app
from platform_svc.common.settings import get_settings
from strategy_svc.ingest.brief_reader import save_brief_facts
from strategy_svc.main import app as strategy_app
from strategy_svc.models.brief_facts import BriefFacts

from api_helpers import (DS01_BRIEF, DS01_CASE, load_fixture, sign_in, start_run, upload_brief,
                         wait_for_run)

pytestmark = pytest.mark.skipif(not DS01_BRIEF.exists(), reason="CH031 demo pack is not present")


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
def target_planner(platform_client):
    return sign_in(platform_client, "target.planner", "SEED_PASSWORD_TARGET_PLANNER")


@pytest.fixture(scope="module")
def ds01_run(platform_client, strategy_client, planner):
    upload_id = upload_brief(platform_client, planner, DS01_BRIEF, DS01_CASE)
    run_id = start_run(strategy_client, planner, upload_id, DS01_CASE)
    final = wait_for_run(strategy_client, planner, run_id)
    assert final["status"] == "succeeded", final
    return run_id


def test_migration_created_the_table_and_is_recorded():
    engine = get_engine(get_settings())
    applied = fetch_one(engine, "SELECT version FROM schema_migrations WHERE version = :v",
                        {"v": "strategy_svc/0001_strategy_v1"})
    assert applied is not None
    count = fetch_one(engine, "SELECT COUNT(*) AS n FROM strategy_brief_facts")
    assert count is not None and count["n"] >= 0


def test_a_run_stores_exactly_one_brief_facts_row(ds01_run):
    engine = get_engine(get_settings())
    rows = fetch_all(engine, "SELECT * FROM strategy_brief_facts WHERE run_id = :r", {"r": ds01_run})
    assert len(rows) == 1
    row = rows[0]
    want = load_fixture("ds01_strategy_expected.json")["brief"]
    assert row["environment_id"] == "nike"
    assert row["dataset_id"] == "DS01"
    assert row["advertiser"] == want["advertiser"]
    assert row["market"] == want["market"]
    assert row["currency"] == want["currency"]
    assert row["objective"] == want["objective"]
    assert row["total_budget"] == want["total_budget"]
    assert row["io_count"] == want["io_count"]
    assert row["line_item_count"] == want["line_item_count"]
    facts = json.loads(row["facts_json"])
    assert len(facts["ios"]) == want["io_count"]
    assert len(facts["line_items"]) == want["line_item_count"]
    assert len(facts["guardrails"]) == want["guardrail_count"]


def test_saving_the_same_run_again_keeps_one_row(ds01_run):
    engine = get_engine(get_settings())
    facts = BriefFacts.from_brief(parse_brief(DS01_BRIEF.read_bytes()), ds01_run, "nike")
    save_brief_facts(engine, facts)
    save_brief_facts(engine, facts)
    count = fetch_one(engine, "SELECT COUNT(*) AS n FROM strategy_brief_facts WHERE run_id = :r", {"r": ds01_run})
    assert count["n"] == 1


def test_brief_facts_route_returns_the_stored_row(strategy_client, planner, ds01_run):
    r = strategy_client.get(f"/api/strategy/v1/runs/{ds01_run}/brief-facts", headers=planner)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["run_id"] == ds01_run
    assert body["advertiser"] == "Northwind Snacks"
    assert body["total_budget"] == 235300
    assert body["facts"]["total_budget"] == 235300
    assert "facts_json" not in body


def test_brief_facts_are_hidden_from_other_environments(strategy_client, target_planner, ds01_run):
    r = strategy_client.get(f"/api/strategy/v1/runs/{ds01_run}/brief-facts", headers=target_planner)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_unknown_run_returns_404(strategy_client, planner):
    r = strategy_client.get("/api/strategy/v1/runs/run_missing/brief-facts", headers=planner)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
