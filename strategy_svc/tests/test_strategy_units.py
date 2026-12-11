"""Unit tests for the brief refinement pipeline parts: extractor, profile, playbook, memory, plan money, Excel.

No HTTP and no database. Uses the simplified DS01 brief and the offline responder.
"""
import io
import json

import openpyxl
import pytest

from platform_svc.common.helpers import ApiError
from strategy_svc.export.excel import LINES_SHEET, MATRIX_SHEET, build_strategy_xlsx
from strategy_svc.ingest.extractors import extract
from strategy_svc.ingest.profile import read_profile
from strategy_svc.services import mock_responder
from strategy_svc.services.config import strategy_config
from strategy_svc.services.context import load_playbook
from strategy_svc.services.memory import fetch, load_memory
from strategy_svc.services.payload import brief_changes_payload, line_items_payload, plan_payload
from strategy_svc.services.plan import assemble, body_errors, checks, matrix_preview, normalise_pct, split_amount

from api_helpers import DS01_BRIEF

pytestmark = pytest.mark.skipif(not DS01_BRIEF.exists(), reason="simplified DS01 pack is not present")
CFG = strategy_config()


@pytest.fixture(scope="module")
def brief():
    return extract(DS01_BRIEF.name, DS01_BRIEF.read_bytes())


@pytest.fixture(scope="module")
def ref(brief):
    profile = read_profile(brief)
    memory = fetch(load_memory(CFG.memory_file), profile, brief.text(), CFG.memory_max_rows)
    playbook = load_playbook(CFG.playbook_file)
    return {"profile": profile, "sheets": [s.summary() for s in brief.sheets], "total_budget": profile["total_budget"],
            "source_upload": {"upload_id": "upl_test", "filename": DS01_BRIEF.name, "sha256": "x",
                              "storage_uri": "local://unused"},
            "memory": memory, "playbook": {k: playbook[k] for k in ("file", "slides", "chars")},
            "_playbook_text": playbook["text"]}


@pytest.fixture(scope="module")
def body(brief, ref):
    payload = json.loads(json.dumps(plan_payload(ref, brief.text(), ref["_playbook_text"], CFG), default=str))
    body = json.loads(mock_responder.respond(payload))
    preview = matrix_preview(body, ref["total_budget"], CFG)
    second = line_items_payload(ref, brief.text(), ref["_playbook_text"], CFG, body, preview)
    assert len(second["slots_to_fill"]) == 18
    body["line_items"] = json.loads(mock_responder.respond(json.loads(json.dumps(second, default=str))))["line_items"]
    third = brief_changes_payload(ref, brief.text(), CFG, body, preview, {"programmatic": 100})
    assert third["plan_split_pct"] and third["total_budget_cell"] == "IO Summary!B15"
    body["cell_changes"] = json.loads(mock_responder.respond(json.loads(json.dumps(third, default=str))))["cell_changes"]
    return body


def test_every_worksheet_becomes_one_data_frame(brief):
    assert [s.name for s in brief.sheets] == ["IO Summary", "Insertion Orders", "Line Items", "Guardrails"]
    frames = brief.frames()
    assert frames["Line Items"].shape == (5, 9)
    assert frames["IO Summary"].loc[15, "B"] == 235300
    assert 'R15: A15="Total budget (USD)" | B15=235300' in brief.text()


def test_unsupported_format_is_refused():
    with pytest.raises(ApiError) as err:
        extract("brief.pdf", b"%PDF-1.4")
    assert err.value.code == "UNSUPPORTED_FORMAT"


def test_profile_reads_labels_and_keeps_the_source_cell(brief):
    profile = read_profile(brief)
    assert profile["brand"] == "Northwind Snacks"
    assert profile["domain"] == "FMCG"
    assert profile["objective"] == "Awareness"
    assert profile["currency"] == "USD"
    assert profile["total_budget"] == 235300
    assert profile["sources"]["total_budget"] == "IO Summary!B15"


def test_playbook_is_read_whole():
    playbook = load_playbook(CFG.playbook_file)
    assert playbook["slides"] >= 30
    assert "Slide 11:" in playbook["text"] and playbook["chars"] > 20000


def test_memory_has_50_campaigns_and_fetches_by_domain():
    rows = load_memory(CFG.memory_file)
    assert len(rows) == 50
    assert all(5 <= len(r["learnings"].splitlines()) <= 10 for r in rows)
    assert all(abs(sum(v for ch in r["allocation_matrix_pct"].values() for v in ch.values()) - 100) < 1e-9
               for r in rows)
    fmcg = fetch(rows, {"domain": "FMCG", "subdomain": None}, "Northwind Snacks", 15)
    assert fmcg["domains"] == ["FMCG"] and len(fmcg["campaigns"]) == 8
    assert fmcg["campaigns"][0]["subdomain"] == "Snacks"          # named in the brief text, so ranked first
    bench = fmcg["benchmark"]["all_fetched"]
    assert bench["campaigns"] == 8 and abs(sum(bench["channel_totals_pct"].values()) - 100) < 0.1
    banking = fetch(rows, {"domain": "Banking", "subdomain": None}, "", 15)
    assert banking["domains"] == ["Financial services"]
    none = fetch(rows, {"domain": "Entertainment", "subdomain": None}, "Atlas Streaming", 15)
    assert none["campaigns"] == [] and none["domains"] == []


def test_money_helpers_add_up_exactly():
    pct = normalise_pct({"a": 1, "b": 1, "c": 1})
    assert round(sum(pct.values()), 2) == 100
    amounts = split_amount(235300, pct)
    assert round(sum(amounts.values()), 2) == 235300


def test_plan_sets_budgets_from_the_total_and_reads_changed_cells(brief, ref, body):
    assert body_errors(body, CFG) == []
    plan, warnings = assemble(body, ref, brief, {"name": "mock", "model": "m", "fallback": False}, "run_x", CFG)
    assert len(plan["insertion_orders"]) == 9
    assert sum(len(io["line_items"]) for io in plan["insertion_orders"]) == 18
    assert len(plan["matrix_explanations"]) == 15
    assert round(sum(io["budget"] for io in plan["insertion_orders"]), 2) == 235300
    assert round(sum(plan["matrix"]["row_totals_pct"].values()), 2) == 100
    for io in plan["insertion_orders"]:
        assert round(sum(li["budget"] for li in io["line_items"]), 2) == io["budget"]
    change = plan["refined_brief"]["cell_changes"][0]
    assert (change["sheet"], change["cell"]) == ("Insertion Orders", "C2")
    assert change["old_value"] == 123600 and change["new_value"] == 111240
    assert plan["split_journey"]["client"]["programmatic"] == 100
    assert plan["layers"]["observed"]["memory"]["campaign_ids"]
    blocking, _ = checks(plan, CFG)
    assert blocking is None


def test_changing_the_total_budget_cell_is_blocked(brief, ref, body):
    bad = json.loads(json.dumps(body))
    bad["cell_changes"] = [{"sheet": "IO Summary", "cell": "B15", "new_value": 300000, "reasoning": "More money."}]
    plan, _ = assemble(bad, ref, brief, {"name": "mock", "model": "m", "fallback": False}, "run_x", CFG)
    blocking, _ = checks(plan, CFG)
    assert blocking[0] == "BUDGET_CHANGED"


def test_unknown_cells_are_dropped_with_a_warning(brief, ref, body):
    odd = json.loads(json.dumps(body))
    odd["cell_changes"] = [{"sheet": "Nope", "cell": "A1", "new_value": 1, "reasoning": "x"},
                           {"sheet": "Line Items", "cell": "Z99", "new_value": 1, "reasoning": "x"}]
    plan, warnings = assemble(odd, ref, brief, {"name": "mock", "model": "m", "fallback": False}, "run_x", CFG)
    assert plan["refined_brief"]["cell_changes"] == [] and len(warnings) == 2


def test_missing_line_items_are_reported(body):
    short = json.loads(json.dumps(body))
    short["line_items"] = short["line_items"][1:]
    assert any("search_awareness needs 2 line items" in e for e in body_errors(short, CFG))


def test_workbook_has_the_brief_sheets_plus_two(brief, ref, body):
    plan, _ = assemble(body, ref, brief, {"name": "mock", "model": "m", "fallback": False}, "run_x", CFG)
    data = build_strategy_xlsx(plan, {"run_id": "run_x", "approved_by": "tester"}, original=DS01_BRIEF.read_bytes())
    book = openpyxl.load_workbook(io.BytesIO(data))
    assert book.sheetnames == ["IO Summary", "Insertion Orders", "Line Items", "Guardrails", MATRIX_SHEET, LINES_SHEET]
    orders = book["Insertion Orders"]
    assert orders["C2"].value == 111240 and orders["C2"].fill.fgColor.rgb.endswith("FFF2CC")
    assert orders["E1"].value == "AI: original value" and orders["E2"].value == "123600"
    assert orders["F1"].value == "AI: why this changed" and orders["F2"].value
    assert book["IO Summary"]["B15"].value == 235300
    lines = book[LINES_SHEET]
    assert lines.max_row == 20                                        # header, 18 lines, total
    assert round(lines.cell(row=20, column=10).value, 2) == 235300


def test_reply_layers_in_the_plan_shape_are_flattened():
    from strategy_svc.services.chat import normalise_reply
    answer = normalise_reply({"reply": "ok", "regenerate_plan": False, "plan": None,
                              "layers": {"observed": "one fact", "analysed": [],
                                         "proposed": {"summary": "s", "highlights": ["a", "b"]},
                                         "justified": [{"why": "because"}]}})
    assert answer["layers"]["observed"] == ["one fact"]
    assert answer["layers"]["proposed"] == ["summary: s", "highlights: a. b."]
    assert answer["layers"]["justified"] == ["because."]


def test_planner_totals_are_applied_exactly(body):
    from strategy_svc.services.plan import apply_requested_totals
    changed = json.loads(json.dumps(body))
    changed["requested_channel_totals"] = {"search": 25, "social": 40, "programmatic": 35}
    assert apply_requested_totals(changed, CFG)
    rows = {c: sum(changed["matrix_pct"][c].values()) for c in CFG.channels}
    assert {c: round(v, 6) for c, v in rows.items()} == {"search": 25, "social": 40, "programmatic": 35}


def test_slot_justifications_are_joined_into_sentences():
    from strategy_svc.services.plan import as_text, sentences
    text = as_text({"role": "Leads awareness", "evidence": "HM-2025-001 showed it.", "measurement": "Judged on vCPM"})
    assert text == "Leads awareness. HM-2025-001 showed it. Judged on vCPM."
    assert sentences(text) == 3


def test_matrix_rows_come_out_exactly_as_requested():
    from strategy_svc.services.plan import matrix_pct
    raw = {"search": {"awareness": 3.333, "consideration": 13.334, "conversion": 8.333},
           "social": {"awareness": 20, "consideration": 13.333, "conversion": 6.667},
           "programmatic": {"awareness": 17.5, "consideration": 11.667, "conversion": 5.833}}
    pct = matrix_pct(raw, CFG)
    rows = {c: round(sum(pct[f"{c}_{s}"] for s in CFG.stages), 2) for c in CFG.channels}
    assert rows == {"search": 25.0, "social": 40.0, "programmatic": 35.0}
    assert round(sum(pct.values()), 2) == 100


def test_brief_must_change_when_the_plan_moves_a_bought_channel(body, ref):
    from strategy_svc.services.pipeline import brief_change_errors
    preview = matrix_preview(body, ref["total_budget"], CFG)
    assert brief_change_errors({"cell_changes": []}, {"programmatic": 100}, preview, CFG)
    assert brief_change_errors({"cell_changes": [{"sheet": "x"}]}, {"programmatic": 100}, preview, CFG) == []
    assert brief_change_errors({"cell_changes": []}, {"programmatic": 0}, preview, CFG) == []


def test_matrix_that_does_not_add_to_100_is_sent_back(body):
    from strategy_svc.services.plan import strategy_errors
    off = json.loads(json.dumps(body))
    off["matrix_pct"] = {c: {s: 20 for s in CFG.stages} for c in CFG.channels}   # adds to 180
    assert any("adds to 180" in e for e in strategy_errors(off, CFG))
