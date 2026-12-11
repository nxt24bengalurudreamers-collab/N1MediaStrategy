"""Tests for the affiliate pipeline. Run: python -m pytest valueAddition/affiliate_dashboard/tests -q"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import affiliate_pipeline as a  # noqa: E402

RULES = json.loads((ROOT / "config" / "affiliate_rules.json").read_text(encoding="utf-8"))


def run(tmp_path):
    return a.run(ROOT / "sample_data" / "affiliate_network_report.csv", ROOT / "sample_data" / "partner_terms.csv",
                 RULES, tmp_path)


def test_indian_number_format():
    assert a.inr(100000) == "₹1,00,000"
    assert a.inr(13617902) == "₹1,36,17,902"


def test_four_layers_and_projection_are_separate(tmp_path):
    ins = run(tmp_path)
    assert {"observed", "analysed", "proposed", "projected", "justified"} <= set(ins)
    assert ins["projected"]["_label"].startswith("PROJECTED")
    for name in ["affiliate_insights.json", "affiliate_partner_summary.csv", "affiliate_daily_trend.csv",
                 "affiliate_dashboard.html"]:
        assert (tmp_path / name).exists()


def test_planted_patterns_are_found(tmp_path):
    ins = run(tmp_path)
    flags = {(f["partner_id"], f["code"]) for f in ins["analysed"]["flags"]}
    assert ("P09", "HIGH_REVERSAL") in flags
    assert ("P09", "COMMISSION_OVER_CONTRACT") in flags
    assert ("P06", "CR_OUTLIER") in flags
    assert ("P10", "CLICK_SPIKE") in flags
    assert ("P05", "TREND_DECLINE") in flags
    tiers = {p["partner_id"]: p["tier"] for p in ins["analysed"]["partners"]}
    assert tiers["P09"] == "Pause" and tiers["P03"] == "Scale"


def test_pii_columns_are_dropped(tmp_path):
    src = (ROOT / "sample_data" / "affiliate_network_report.csv").read_text(encoding="utf-8").splitlines()
    lines = [src[0] + ",customer_email"] + [line + ",x@example.com" for line in src[1:]]
    report = tmp_path / "with_pii.csv"
    report.write_text("\n".join(lines), encoding="utf-8")
    ins = a.run(report, ROOT / "sample_data" / "partner_terms.csv", RULES, tmp_path / "out")
    assert ins["observed"]["data_quality"]["pii_columns_dropped"] == ["customer_email"]
    assert "x@example.com" not in (tmp_path / "out" / "affiliate_insights.json").read_text(encoding="utf-8")
