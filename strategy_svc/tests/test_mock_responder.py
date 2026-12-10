"""Offline responder: DS01 and DS02 give the expected numbers, a schema-valid plan, and the same output for the same input.

The payload is built the way the pipeline builds it (services/facts.py and services/payload.py), so the responder
sees the same data the real model would see.
"""
import json
from types import SimpleNamespace

import pytest

from platform_svc.services.brief import parse_brief
from platform_svc.llm import extract_json
from platform_svc.schemas.plan_contract import plan_schema, schema_errors
from platform_svc.common.settings import PROJECT_ROOT, get_settings
from strategy_svc.models.brief_facts import BriefFacts
from strategy_svc.services.assembly import assemble
from strategy_svc.services.checks import checks
from strategy_svc.services.facts import build_reference
from strategy_svc.services.mock_responder import respond
from strategy_svc.services.payload import base_payload, chat_payload

from api_helpers import DS01_BRIEF, DS02_BRIEF, load_fixture

pytestmark = pytest.mark.skipif(not DS01_BRIEF.exists(), reason="CH031 demo pack is not present")

PROVIDER = {"name": "mock", "model": "mock-deterministic", "fallback": False}
CASES = [("ds01_strategy_expected.json", DS01_BRIEF), ("ds02_strategy_expected.json", DS02_BRIEF)]


def _priors() -> dict:
    return json.loads((PROJECT_ROOT / get_settings().channel_mix_priors_file).read_text(encoding="utf-8"))


def _build(path, run_id: str = "run_test"):
    """Brief, facts, reference and payload for one brief, built as the pipeline builds them."""
    brief = parse_brief(path.read_bytes())
    priors = _priors()
    upload = {"upload_id": "upl_test", "filename": path.name, "sha256": "0" * 64}
    ref = build_reference(brief, upload, priors, get_settings())
    facts = BriefFacts.from_brief(brief, run_id, "nike")
    ctx = SimpleNamespace(params={"brief": facts.brief, "reference": json.loads(json.dumps(ref, default=str)),
                                  "priors": priors})
    payload = base_payload(ctx, "strategy_plan")
    payload["output_schema_name"] = "plan.v1"
    return ctx, facts, ref, payload


def _plan(path, run_id: str = "run_test"):
    ctx, facts, ref, payload = _build(path, run_id)
    text = respond(payload)
    plan = assemble(extract_json(text), ref, PROVIDER, run_id)
    return ctx, facts, plan


@pytest.mark.parametrize("fixture_name,path", CASES)
def test_numbers_match_the_fixture(fixture_name, path):
    expected = load_fixture(fixture_name)
    _, facts, plan = _plan(path)

    brief = expected["brief"]
    assert facts.advertiser == brief["advertiser"]
    assert facts.market == brief["market"]
    assert facts.currency == brief["currency"]
    assert facts.objective == brief["objective"]
    assert facts.total_budget == brief["total_budget"]
    assert facts.io_count == brief["io_count"]
    assert facts.line_item_count == brief["line_item_count"]
    assert len(plan["guardrails"]) == brief["guardrail_count"]

    assert plan["budget"]["total"] == brief["total_budget"]
    assert plan["budget"]["allocated"] == brief["total_budget"]
    assert plan["budget"]["within_budget"] is True
    assert plan["budget"]["unallocated"] == 0

    split = {c["channel"]: c for c in plan["channel_split"]}
    for channel, want in expected["channel_split"].items():
        assert split[channel]["share_pct"] == want["share_pct"], channel
        assert split[channel]["amount"] == want["amount"], channel
        assert split[channel]["role"] == want["role"], channel
    assert sum(1 for c in plan["channel_split"] if c["role"] == "lead") == 1

    layers = plan["layers"]
    assert len(layers["observed"]["items"]) == expected["layers"]["observed_count"]
    assert len(layers["analysed"]["calculations"]) == expected["layers"]["analysed_count"]
    reconciliation = next(c for c in layers["analysed"]["calculations"] if c["id"] == "A-02")
    assert reconciliation["value"] == expected["layers"]["reconciliation_difference"]

    ios = plan["insertion_orders"]
    assert len(ios) == expected["insertion_orders"]["total"]
    assert sum(1 for io in ios if io["status"] != "proposed") == expected["insertion_orders"]["existing_or_resized"]
    assert sum(1 for io in ios if io["status"] == "proposed") == expected["insertion_orders"]["proposed"]
    for io_id, want in expected["insertion_orders"]["resized"].items():
        io = next(i for i in ios if i["io_id"] == io_id)
        assert io["budget"] == want["budget"] and io["status"] == want["status"]

    lines = {li["line_item_id"]: li for io in ios for li in io["line_items"]}
    for line_id in expected["line_items"]["resized_programmatic"]:
        assert lines[line_id]["channel"] == "programmatic"
        assert lines[line_id]["status"] == "resized"
        assert lines[line_id]["basis"] == "brief"
    for want in expected["line_items"]["proposed"]:
        line = lines[want["line_item_id"]]
        assert line["channel"] == want["channel"]
        assert line["budget"] == want["budget"]
        assert line["kpi"]["name"] == want["kpi"]
        assert line["kpi"]["target"] == want["kpi_target"]
        assert line["basis"] == want["basis"]


@pytest.mark.parametrize("fixture_name,path", CASES)
def test_assembled_plan_is_schema_valid(fixture_name, path):
    _, _, plan = _plan(path)
    assert schema_errors(plan_schema(), plan) == []
    assert plan["use_case"] == "strategy"
    assert plan["plan_meta"]["provider"]["prompt_version"] == "strategy.v1"


@pytest.mark.parametrize("fixture_name,path", CASES)
def test_code_checks_pass_on_the_mock_plan(fixture_name, path):
    _, facts, plan = _plan(path)
    blocking, warnings, grounding_ok = checks(plan, facts.brief)
    assert blocking is None
    assert grounding_ok is True
    assert warnings == []


def test_guardrails_stay_not_evaluated_for_strategy():
    expected = load_fixture("guardrail_statuses_expected.json")
    for fixture_name, path in CASES:
        dataset = fixture_name.split("_")[0].upper()
        _, _, plan = _plan(path)
        got = [{"guardrail_id": g["guardrail_id"], "metric": g["metric"], "operator": g["operator"],
                "status": g["status"]} for g in plan["guardrails"]]
        assert got == expected["by_dataset"][dataset], dataset
        assert all(g["observed_value"] is None for g in plan["guardrails"])


def test_same_input_gives_the_same_output():
    _, _, _, payload = _build(DS01_BRIEF)
    assert respond(payload) == respond(payload)


def test_change_request_shifts_points_and_keeps_the_total():
    expected = load_fixture("ds01_strategy_expected.json")["change_request"]
    ctx, facts, plan = _plan(DS01_BRIEF)
    chat = chat_payload(ctx, expected["message"], [], plan)
    answer = json.loads(respond(chat))
    assert answer["regenerate_plan"] is True
    new_split = {c["channel"]: c for c in answer["plan"]["channel_split"]}
    for channel, share in expected["expected_shares"].items():
        assert new_split[channel]["share_pct"] == share, channel
    for channel, amount in expected["expected_amounts"].items():
        assert new_split[channel]["amount"] == amount, channel
    assert round(sum(c["amount"] for c in answer["plan"]["channel_split"]), 2) == expected["expected_total"]


def test_question_does_not_regenerate_the_plan():
    ctx, facts, plan = _plan(DS01_BRIEF)
    chat = chat_payload(ctx, "What is the programmatic share and why?", [], plan)
    answer = json.loads(respond(chat))
    assert answer["regenerate_plan"] is False
    assert answer["plan"] is None
