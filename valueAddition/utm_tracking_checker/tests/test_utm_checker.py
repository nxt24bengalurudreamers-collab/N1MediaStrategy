"""Tests for the UTM checker. Run: python -m pytest valueAddition/utm_tracking_checker/tests -q"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import utm_checker as u  # noqa: E402

RULES = u.load_rules(ROOT / "config" / "naming_rules.json")


def check(url, platform="Google Ads", campaign="northwind_us_awareness_202612", ad="rsa_brand_01"):
    return u.check_single_url(url, platform, campaign, ad, RULES)


def codes(res):
    return {i["code"] for i in res["issues"]}


def test_clean_url_passes():
    res = check("https://www.northwindsnacks.com/?utm_source=google&utm_medium=cpc"
                "&utm_campaign=northwind_us_awareness_202612&utm_content=rsa_brand_01")
    assert res["status"] == "pass" and res["score"] == 100


def test_pitch_example_case_is_flagged_and_fixed():
    res = check("https://www.northwindsnacks.com/?utm_source=Google&utm_medium=CPC"
                "&utm_campaign=northwind_us_awareness_202612&utm_content=rsa_brand_01")
    assert "CASE_MISMATCH" in codes(res)
    assert "utm_source=google&utm_medium=cpc" in res["suggested_url"]


def test_missing_tags_are_inferred_from_platform():
    res = check("https://shop.northwindsnacks.com/", platform="Meta", ad="Video 01")
    assert "MISSING_REQUIRED" in codes(res)
    assert "utm_source=facebook" in res["suggested_url"] and "utm_medium=paid_social" in res["suggested_url"]
    assert "utm_content=video_01" in res["suggested_url"]


def test_platform_mismatch_and_fragment():
    res = check("https://www.northwindsnacks.com/#utm_source=google&utm_medium=paid_social"
                "&utm_campaign=northwind_us_awareness_202612&utm_content=rsa_brand_01", platform="Meta")
    assert {"UTM_IN_FRAGMENT", "PLATFORM_MISMATCH"} <= codes(res)
    assert "#" not in res["suggested_url"]


def test_unapproved_domain_needs_manual_review():
    res = check("https://evil.example.com/?utm_source=google&utm_medium=cpc"
                "&utm_campaign=northwind_us_awareness_202612&utm_content=rsa_brand_01")
    assert res["needs_manual_review"] and "DOMAIN_NOT_APPROVED" in codes(res)


def test_sample_run_writes_outputs(tmp_path):
    summary = u.run(u.load_rows(ROOT / "sample_data" / "campaign_urls.csv"), RULES, tmp_path,
                    ROOT / "sample_data" / "campaign_urls.csv")
    assert {"observed", "analysed", "proposed", "justified"} <= set(summary)
    for name in ["utm_check_results.csv", "utm_check_summary.json", "utm_check_report.html"]:
        assert (tmp_path / name).exists()
