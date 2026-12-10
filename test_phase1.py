import csv
import json
import os
import tempfile
import threading
import unittest
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError
from unittest import mock
from urllib.request import Request, urlopen

import channels
import strategy
from app import Audit, Prototype, Server
from engine import cross_platform_plan, dv_plan, money_input, review
from scenario_pack import PACK, RATINGS, build_pack
from sources import CASE_IDS, DV_ROOT, SET_A_ROOT, SOCIAL_ROOT, load_campaigns, load_planning_example, load_social


class PhaseOneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.campaigns = load_campaigns(DV_ROOT)

    def test_plans_reconcile_and_honor_every_cap(self):
        for campaign in self.campaigns.values():
            with self.subTest(case=campaign.id):
                full = dv_plan(campaign, campaign.budget)
                self.assertEqual(full["total_cents"], campaign.budget)
                ceiling = campaign.budget * 3 // 4
                reduced = dv_plan(campaign, ceiling)
                self.assertEqual(reduced["total_cents"], ceiling)
                for io_id, cap in campaign.io_budgets.items():
                    self.assertLessEqual(sum(r["amount_cents"] for r in reduced["rows"] if r["io_id"] == io_id), cap)
                for row in reduced["rows"]:
                    self.assertLessEqual(row["amount_cents"], row["signed_cents"])
                    if row["deal"]:
                        self.assertEqual(row["amount_cents"], row["signed_cents"])

    def test_insufficient_ceiling_or_audience_cannot_exclude_locked_deal(self):
        ds01 = self.campaigns["DS01"]
        with self.assertRaisesRegex(ValueError, "deal-backed"):
            dv_plan(ds01, 7_000_000)
        ds02 = self.campaigns["DS02"]
        audience = next(line.audience for line in ds02.lines if "Retargeting" in line.name)
        with self.assertRaisesRegex(ValueError, "exclude a deal-backed"):
            dv_plan(ds02, ds02.budget, audience)

    def test_audience_caps_can_leave_budget_unallocated(self):
        campaign = self.campaigns["DS04"]
        line = next(r for r in campaign.lines if "Retargeting" in r.name)
        plan = dv_plan(campaign, campaign.budget, line.audience)
        self.assertEqual([r["id"] for r in plan["rows"]], [line.id])
        self.assertEqual(plan["total_cents"], line.budget)
        self.assertEqual(plan["unallocated_cents"], campaign.budget - line.budget)

    def test_budget_input_is_positive_finite_and_uses_currency_precision(self):
        for value in ("0", "NaN", "1.001", "100.01", "-10"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                money_input(value, 10_000, "USD")
        with self.assertRaisesRegex(ValueError, "whole yen"):
            money_input("100.01", 100_000, "JPY")

    def test_q1_does_not_override_viewability(self):
        observed = review(self.campaigns["DS01"])
        self.assertEqual(observed["spent_cents"], 7_656_018)
        line = next(r for r in observed["lines"] if r["channel"] == "Display")
        self.assertEqual(line["quadrant"], "Q1")
        self.assertTrue(line["quality_hold"])
        self.assertAlmostEqual(line["guardrails"][0]["value"], 0.6674, places=4)
        self.assertEqual(observed["draft"]["line_id"], line["id"])
        self.assertEqual(observed["draft"]["budget_delta_cents"], 0)
        self.assertIsNotNone(observed["draft"]["supply"])

    def test_lumora_cpa_is_weighted_from_totals_and_spend_moved_opposite(self):
        observed = review(self.campaigns["DS02"])
        line = next(r for r in observed["lines"] if r["id"] == "741167853")
        self.assertEqual((line["prior"]["conversions"], line["latest"]["conversions"]), (19, 13))
        self.assertAlmostEqual(line["actual"], 2070.58 / 13)
        self.assertEqual(line["quadrant"], "Q2")
        self.assertLess(line["spend_delta"], 0)
        self.assertGreater(line["kpi_delta"], 0.10)

    def test_missing_delivery_date_blocks_recommendation(self):
        campaign = self.campaigns["DS01"]
        incomplete = replace(campaign, daily=campaign.daily[1:])
        observed = review(incomplete)
        affected = observed["lines"][0]
        self.assertIsNone(affected["quadrant"])
        self.assertIn("missing dates", " ".join(affected["flags"]))
        self.assertEqual(observed["draft"]["action"], "data_qa")

    def test_targeting_change_and_closed_flight_have_distinct_actions(self):
        ds04 = review(self.campaigns["DS04"])
        affected = next(r for r in ds04["lines"] if r["id"] == ds04["draft"]["line_id"])
        self.assertEqual(ds04["draft"]["action"], "targeting_test")
        self.assertEqual(affected["quadrant"], "Q3")
        self.assertEqual(affected["geo"], "Maharashtra; Karnataka")
        self.assertTrue(affected["quality_hold"])
        ds05 = review(self.campaigns["DS05"])
        closed_line = next(r for r in ds05["lines"] if r["id"] == ds05["draft"]["line_id"])
        self.assertEqual(ds05["days_left"], 0)
        self.assertEqual(ds05["draft"]["action"], "closeout")
        self.assertEqual(closed_line["exhausted_date"], "2026-12-04")
        self.assertIsNone(closed_line["index"])

    @unittest.skipUnless(SET_A_ROOT.is_dir(), "Optional Set A download not present")
    def test_cross_platform_working_budget_has_its_own_fee_basis(self):
        example = load_planning_example(SET_A_ROOT)
        self.assertEqual((example["gross_cents"], example["working_cents"]), (5_900_000, 4_814_400))
        plan = cross_platform_plan(example, 4_814_400)
        self.assertEqual({group["platform"]: group["amount_cents"] for group in plan["groups"]},
                         {"Google Ads": 1_468_800, "Microsoft Advertising": 734_400,
                          "Meta": 897_600, "DV360": 1_713_600})
        with self.assertRaises(ValueError):
            cross_platform_plan(example, 5_900_000)

    def test_feedback_pack_matches_sources_and_has_25_distinct_rows(self):
        pack = build_pack(DV_ROOT)
        with (PACK / "scenarios.jsonl").open(encoding="utf-8") as file:
            written = [json.loads(line) for line in file]
        with (PACK / "scenarios.csv").open(newline="", encoding="utf-8") as file:
            readable = list(csv.DictReader(file))
        self.assertEqual(written, pack)
        self.assertEqual([r["scenario_id"] for r in readable], [r["scenario_id"] for r in pack])
        self.assertEqual(len({r["scenario_id"] for r in pack}), 25)
        self.assertEqual(Counter((r["campaign_id"], r["rating"]) for r in pack),
                         Counter((case, level) for case in CASE_IDS for level in RATINGS))
        for row in pack:
            self.assertTrue(row["feedback"]["next_revision"])
            self.assertFalse(row["expected_fields"]["applied"])
            self.assertEqual(row["expected_fields"]["approval_status"], "pending")
            self.assertNotIn("_answer_key", json.dumps(row["input"]))

    def test_api_records_decision_once_and_keeps_snapshot_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "audit.sqlite3"
            with Server(0, Prototype(DV_ROOT, None, db)) as server:
                thread = threading.Thread(target=server.serve_forever)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}"

                def call(path, body=None):
                    request = Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                      headers={"Content-Type": "application/json"})
                    with urlopen(request, timeout=5) as response:
                        return json.load(response)

                try:
                    with self.assertRaises(HTTPError) as bad:
                        call("/api/plan", {"campaign": "DS01", "budget": "235301"})
                    self.assertEqual(bad.exception.code, 400)
                    pending = call("/api/drafts", {"campaign": "DS04", "status": "approved"})
                    self.assertEqual(pending["status"], "pending")
                    id_ = pending["id"]
                    route = f"/api/drafts/{id_}/decision"
                    with self.assertRaises(HTTPError) as blank:
                        call(route, {"reviewer": "QA", "reason": " ", "choice": "approved"})
                    self.assertEqual(blank.exception.code, 400)
                    result = call(route, {"reviewer": "QA", "reason": "Confirm scope", "choice": "approved"})
                    self.assertFalse(result["applied"])
                    with self.assertRaises(HTTPError) as conflict:
                        call(route, {"reviewer": "QA", "reason": "Overwrite", "choice": "rejected"})
                    self.assertEqual(conflict.exception.code, 409)
                    pending = call("/api/drafts", {"campaign": "DS05"})
                    call(f"/api/drafts/{pending['id']}/decision",
                         {"reviewer": "QA", "reason": "Needs reconciliation", "choice": "rejected"})
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
            rejected, saved = Audit(db).list()
            self.assertEqual(rejected["status"], "rejected")
            self.assertEqual((saved["status"], saved["reason"], saved["reviewer"]), ("approved", "Confirm scope", "QA"))
            self.assertEqual(saved["snapshot"]["proposal"]["action"], "targeting_test")
            self.assertFalse(saved["applied"])


@unittest.skipUnless(SOCIAL_ROOT.is_dir(), "Optional social dataset download not present")
class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dv = load_campaigns(DV_ROOT)
        cls.social = load_social(SOCIAL_ROOT)
        cls.records = channels.records(dv, {k: review(c) for k, c in dv.items()}, cls.social,
                                       {k: channels.social_review(c) for k, c in cls.social.items()})

    def test_social_loader_drops_generator_issue_rows(self):
        self.assertEqual(len(self.social), 30)
        for campaign in self.social.values():
            self.assertFalse(any(r["Changed_By"] == "synthetic.system" for r in campaign.changes))

    def test_tracking_and_quality_issues_surface_per_channel(self):
        summary = {c["channel"]: c for c in channels.channel_summary(self.records, "LeadGen")["channels"]}
        self.assertEqual(summary["LinkedIn"]["status"], "Fix tracking first")
        self.assertIsNone(summary["LinkedIn"]["index"])
        self.assertEqual(summary["Meta"]["status"], "Fix quality first")
        meta_ivt = [f for f in summary["Meta"]["findings"] if f["type"] == "Quality" and "Invalid traffic" in f["text"]]
        self.assertTrue(meta_ivt)

    def test_channel_plan_respects_ceiling_cap_and_availability(self):
        ceiling = 100_000_050
        plan = channels.channel_plan(self.records, "Conversions", "CPA", 450, ceiling, "INR", 0.5, [])
        self.assertEqual(plan["total_cents"] + plan["unallocated_cents"], ceiling)
        self.assertLessEqual(max(r["amount_cents"] for r in plan["rows"]), ceiling // 2 + 100)
        self.assertEqual(plan["unallocated_cents"], 50)
        leads = channels.channel_plan(self.records, "LeadGen", "CPL", 650, 10_000_000, "INR", 0.6, [])
        self.assertEqual([r["channel"] for r in leads["rows"]], ["DV360"])
        self.assertEqual({r["channel"] for r in leads["excluded"]}, {"LinkedIn", "Meta"})
        with self.assertRaisesRegex(ValueError, "TikTok: TikTok is not available in India"):
            channels.channel_plan(self.records, "VideoViews", "CPV", 0.8, 10_000_000, "INR", 0.6, [], "IN")

    def test_capped_allocation_never_exceeds_total_or_cap(self):
        result = channels.capped_allocation(1001, {"a": 5.0, "b": 1.0, "c": 1.0}, 500)
        self.assertEqual(result["a"], 500)
        self.assertEqual(sum(result.values()), 1001)
        self.assertEqual(sum(channels.capped_allocation(10, {"a": 1.0}, 6).values()), 6)

    def test_channel_mix_draft_is_rebuilt_server_side(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "audit.sqlite3"
            with Server(0, Prototype(DV_ROOT, None, db, SOCIAL_ROOT)) as server:
                thread = threading.Thread(target=server.serve_forever)
                thread.start()
                body = {"kind": "channel_mix", "objective": "Conversions", "kpi": "CPA", "target": "450",
                        "market": "", "currency": "INR", "budget": "1000000", "max_share": "60", "excluded": [],
                        "plan": {"rows": "forged"}}
                try:
                    request = Request(f"http://127.0.0.1:{server.server_port}/api/drafts", data=json.dumps(body).encode(),
                                      headers={"Content-Type": "application/json"})
                    with urlopen(request, timeout=5) as response:
                        self.assertEqual(json.load(response)["status"], "pending")
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
            (saved,) = Audit(db).list()
            self.assertEqual(saved["campaign_id"], "MIX-Conversions")
            self.assertEqual(saved["snapshot"]["plan"]["total_cents"], 100_000_000)
            self.assertFalse(saved["applied"])


def post(port: int, path: str, body: dict) -> dict:
    request = Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=10) as response:
        return json.load(response)


@unittest.skipUnless(SOCIAL_ROOT.is_dir(), "Optional social dataset download not present")
class StrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.app = Prototype(DV_ROOT, None, Path(cls.scratch.name) / "audit.sqlite3", SOCIAL_ROOT)

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def test_dv_brief_extraction_derives_primary_kpi_from_lines(self):
        brief = self.app.extract_bundled("DS02")
        self.assertEqual((brief["advertiser"], brief["objective"], brief["currency"]), ("Lumora Skincare", "Conversions", "GBP"))
        self.assertEqual(brief["budget_ceiling"], 65800)
        cpa = [line for line in brief["lines"] if line["kpi"] == "CPA"]
        expected = sum(line["kpi_target"] * line["budget"] for line in cpa) / sum(line["budget"] for line in cpa)
        self.assertAlmostEqual(brief["primary_kpi"]["target"], expected, places=3)

    def test_llm_output_breaking_guardrails_is_blocked_not_fixed(self):
        brief = self.app.extract_bundled("DS04")

        def rogue(messages, context):
            self.assertIn("Saffron Home Loans", messages[1]["content"])
            self.assertTrue(context["advertiser_history"])
            return {"summary": "Push Meta.", "assumptions": [], "risks": [], "excluded_channels": [],
                    "channel_mix": [
                        {"channel": "Meta", "role": "lead", "budget": brief["budget_ceiling"], "rationale": "Cheap leads.",
                         "evidence_refs": ["SOC-DS04"], "playbook_refs": ["PB-16-TREE"], "confidence": "high"},
                        {"channel": "DV360", "role": "support", "budget": 1, "rationale": "Top up.",
                         "evidence_refs": ["DS99"], "playbook_refs": ["PB-99"], "confidence": "low"}]}, "fake", "llm"

        result = strategy.generate(brief, self.app.records, 0.6, rogue)
        rules = {v["rule_id"] for v in result["guardrail_check"]["violations"]}
        self.assertEqual(result["status"], "blocked_guardrail")
        self.assertTrue({"PB-23-QUALITY", "BUDGET-CEILING", "CITATION", "PB-17-MVS"} <= rules, rules)
        self.assertFalse(result["approval"]["applied"])

    def test_llm_endpoint_round_trip_and_unconfigured_error(self):
        captured = {}

        class FakeLLM(BaseHTTPRequestHandler):
            def do_POST(self):
                captured["auth"] = self.headers["Authorization"]
                messages = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"]
                context = json.loads(messages[1]["content"])["advertiser_context"]
                reply, _, _ = strategy.sample_responder(messages, context)
                body = json.dumps({"model": "fake-1", "choices": [{"message": {"content": json.dumps(reply)}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        llm = HTTPServer(("127.0.0.1", 0), FakeLLM)
        threading.Thread(target=llm.serve_forever, daemon=True).start()
        with Server(0, self.app) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            port = server.server_port
            try:
                brief_id = post(port, "/api/brief/extract", {"campaign": "DS02"})["brief_id"]
                with mock.patch.dict(os.environ, {"OPENAI_BASE_URL": "", "OPENAI_API_KEY": "", "OPENAI_MODEL": ""}):
                    with self.assertRaises(HTTPError) as failure:
                        post(port, "/api/strategy", {"brief_id": brief_id, "engine": "llm"})
                    self.assertEqual(failure.exception.code, 503)
                env = {"OPENAI_BASE_URL": f"http://127.0.0.1:{llm.server_port}/v1", "OPENAI_API_KEY": "test-key",
                       "OPENAI_MODEL": "fake-1"}
                with mock.patch.dict(os.environ, env):
                    result = post(port, "/api/strategy", {"brief_id": brief_id, "engine": "llm", "max_share": "60"})
            finally:
                server.shutdown()
                thread.join(timeout=5)
                llm.shutdown()
                llm.server_close()
        self.assertEqual(captured["auth"], "Bearer test-key")
        self.assertEqual((result["generated_by"]["engine"], result["status"]), ("llm", "pending_review"))
        self.assertLessEqual(result["budget_summary"]["allocated"], result["budget_summary"]["ceiling"])
        self.assertTrue(all(c["share_pct"] <= 60 for c in result["channel_mix"]))


if __name__ == "__main__":
    unittest.main()
