"""Proposal assembly and checks, mock responder, and the historical memory (sections 6 to 8 of the pipeline doc)."""
from __future__ import annotations

import copy
import json

import pytest

from optimization_svc.services import mock_responder
from optimization_svc.services.memory import add_from_run, all_rows, ensure_seeded, fetch_similar
from optimization_svc.services.payload import build_payload
from optimization_svc.services.proposal import assemble, body_errors, checks, parse_body
from platform_svc.common.db import get_engine
from platform_svc.common.settings import Settings, get_settings


@pytest.fixture(scope="module")
def engine():
    return get_engine(get_settings())


@pytest.fixture(scope="module")
def ref(ds01_inputs, engine):
    cfg = ds01_inputs["cfg"]
    ensure_seeded(engine, cfg)
    brief = ds01_inputs["brief"]
    memory = json.loads(json.dumps(fetch_similar(engine, brief, "Northwind Snacks FMCG awareness", 10, 8,
                                                 brief.get("vertical"), brief.get("subdomain")), default=str))
    analysis = json.loads(json.dumps(ds01_inputs["analysis"], default=str))
    return {"campaign": {"advertiser": brief["advertiser"], "vertical": brief["vertical"], "subdomain": None,
                         "market": "US", "currency": "USD", "objective": "awareness",
                         "campaign_name": brief["campaign_name"], "campaign_id": brief["campaign_id"],
                         "flight_start": "2026-11-15", "flight_end": "2026-12-14", "flight_days": 30},
            "analysis": analysis, "pivots": json.loads(json.dumps(ds01_inputs["pivots"], default=str)),
            "highlights": ds01_inputs["highlights"], "memory": memory,
            "playbook": {"file": "playbook.md", "slides": 1, "chars": 10, "chars_sent": 10},
            "source_files": [], "dataset": {}, "source_upload": {"upload_id": "u", "filename": "f", "sha256": "s"},
            "brief_ios": [], "brief_lines": [], "brief_guardrails": []}


def mock_body(ref, cfg):
    payload = build_payload("optimization_plan", ref, "Slide 3:\nFix guardrails like viewability first\n\n"
                                                       "Slide 7:\nOptimise toward the best KPI index", cfg, Settings())
    return json.loads(mock_responder.respond(payload))


def test_memory_seed_has_50_rows_and_fetches_the_same_domain(engine, ref):
    rows = [r for r in all_rows(engine) if r["source"] == "synthetic_seed"]
    assert len(rows) == 50
    assert ref["memory"]["rows"] and all(r["domain"] == "FMCG" for r in ref["memory"]["rows"])
    assert ref["memory"]["rows"][0]["subdomain"] == "Snacks"          # "Snacks" is in the brief text


def test_mock_body_passes_the_contract_and_assembles_within_budget(ds01_inputs, ref):
    cfg = ds01_inputs["cfg"]
    body = mock_body(ref, cfg)
    known = {l["line_item_id"] for l in ref["analysis"]["line_items"]}
    assert body_errors(body, known, cfg) == []
    plan, warnings = assemble(body, ref, {"name": "mock", "model": "m", "fallback": False}, "run_x", cfg, Settings())
    blocking, _ = checks(plan)
    assert blocking is None
    assert plan["verdict"]["level"] == "very_necessary" and plan["verdict"]["agrees_with_code"]
    new_total = sum(io["new_remaining"] for io in plan["proposal"]["insertion_orders"])
    assert new_total == pytest.approx(158739.82, abs=0.01)
    assert plan["budget"]["allocated"] == pytest.approx(235300.0, abs=0.01)
    display = next(li for io in plan["proposal"]["insertion_orders"] for li in io["line_items"]
                   if li["line_item_id"] == "449510515")
    assert display["change_pct"] == pytest.approx(-15.0, abs=0.01) and display["settings_changes"]
    assert 5 <= len(plan["reasoning"]["lines"]) <= 10 and plan["reasoning"]["memory_refs"]
    for layer in ("observed", "analysed", "proposed", "justified"):
        assert plan["layers"][layer]


def test_code_rescales_a_model_allocation_that_misses_the_remaining_budget(ds01_inputs, ref):
    cfg = ds01_inputs["cfg"]
    body = mock_body(ref, cfg)
    for li in body["proposal"]["line_items"]:
        li["new_remaining_budget"] = 10000.0
    plan, warnings = assemble(body, ref, {"name": "mock", "model": "m", "fallback": False}, "r", cfg, Settings())
    assert any("reconciled" in w for w in warnings)
    assert sum(io["new_remaining"] for io in plan["proposal"]["insertion_orders"]) == pytest.approx(158739.82, abs=0.01)
    assert checks(plan)[0] is None


def test_reconcile_keeps_the_model_cut_when_the_sum_is_short(ds01_inputs, ref):
    cfg = ds01_inputs["cfg"]
    body = mock_body(ref, cfg)
    base = {l["line_item_id"]: l["remaining_budget"] for l in ref["analysis"]["line_items"]}
    for li in body["proposal"]["line_items"]:
        li["new_remaining_budget"] = 0.0 if li["line_item_id"] == "449510515" else base[li["line_item_id"]]
    plan, warnings = assemble(body, ref, {"name": "mock", "model": "m", "fallback": False}, "r", cfg, Settings())
    lines = {li["line_item_id"]: li for io in plan["proposal"]["insertion_orders"] for li in io["line_items"]}
    assert lines["449510515"]["new_remaining"] == 0.0                         # the cut stays a cut
    assert all(lines[k]["new_remaining"] > base[k] for k in base if k != "449510515")
    assert any("pauses the line" in w for w in warnings)
    assert checks(plan)[0] is None


def test_strict_mode_rejects_a_proposal_that_ignores_its_verdict(ds01_inputs, ref):
    from optimization_svc.services.proposal import strict_context
    cfg = ds01_inputs["cfg"]
    body = mock_body(ref, cfg)
    baseline, failing = strict_context(ref["analysis"])
    for li in body["proposal"]["line_items"]:
        li["new_remaining_budget"] = baseline[li["line_item_id"]]
        li["settings_changes"] = []
    body["proposal"]["dimension_actions"] = []
    known = set(baseline)
    errors = body_errors(body, known, cfg, sum(baseline.values()), baseline, failing)
    assert any("changes nothing" in e for e in errors) and any("fails a guardrail" in e for e in errors)


def test_contract_errors_are_reported_for_repair(ds01_inputs, ref):
    cfg = ds01_inputs["cfg"]
    known = {l["line_item_id"] for l in ref["analysis"]["line_items"]}
    body = mock_body(ref, cfg)
    bad = copy.deepcopy(body)
    bad["verdict"]["level"] = "maybe"
    bad["proposal"]["line_items"][0]["line_item_id"] = "999"
    errors = body_errors(bad, known, cfg)
    assert any("verdict.level" in e for e in errors) and any("999" in e for e in errors)
    assert parse_body("not json", known, cfg)[1]


def test_divergent_verdict_and_unknown_memory_are_warned(ds01_inputs, ref):
    cfg = ds01_inputs["cfg"]
    body = mock_body(ref, cfg)
    body["verdict"]["level"] = "no_need"
    body["reasoning"]["memory_refs"] = ["OM-NOT-REAL"]
    _, warnings = assemble(body, ref, {"name": "mock", "model": "m", "fallback": False}, "r", cfg, Settings())
    assert any("differs from the code signal" in w for w in warnings)
    assert any("no_need" in w and "moves" in w for w in warnings)
    assert any("OM-NOT-REAL" in w for w in warnings)


def test_an_approved_plan_adds_one_memory_row(ds01_inputs, ref, engine):
    cfg = ds01_inputs["cfg"]
    plan, _ = assemble(mock_body(ref, cfg), ref, {"name": "mock", "model": "m", "fallback": False}, "run_mem", cfg,
                       Settings())
    before = len(all_rows(engine))
    memory_id = add_from_run(engine, plan, {"approval_id": "apr_x", "environment_id": "nike", "approved_by": "p"},
                             "client asked to protect CTV")
    rows = all_rows(engine)
    assert len(rows) == before + 1
    row = next(r for r in rows if r["memory_id"] == memory_id)
    assert row["source"] == "pipeline" and row["checkpoint_day"] == 10 and row["domain"] == "FMCG"
    assert "protect CTV" in row["planner_notes"] and row["kpi_snapshot"]


def test_memory_fetch_never_reads_another_environment(ds01_inputs, ref, engine):
    cfg = ds01_inputs["cfg"]
    plan, _ = assemble(mock_body(ref, cfg), ref, {"name": "mock", "model": "m", "fallback": False}, "run_iso", cfg,
                       Settings())
    memory_id = add_from_run(engine, plan, {"approval_id": "apr_iso", "environment_id": "target", "approved_by": "t"},
                             "")
    brief = ds01_inputs["brief"]

    def ids(env):
        found = fetch_similar(engine, brief, "Northwind Snacks", 10, 100, "FMCG", None, env)
        return {r["memory_id"] for r in found["rows"]}
    assert memory_id in ids("target")
    assert memory_id not in ids("nike")
    assert any(i.startswith("OM-SEED") for i in ids("nike"))
