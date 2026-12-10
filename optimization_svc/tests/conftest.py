"""Shared set-up for the optimization tests.

Puts the three source folders on sys.path, then calls the platform test helper: one temporary SQLite file and one
temporary object store for every service in the run, LLM provider mock, and the platform bootstrap (migrations,
seed users). Threshold variables are removed from the environment, so the fixtures (which assume the documented
defaults) hold on any machine. Dataset tests skip cleanly when the CH031 pack is not present.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for part in ("platform_svc/src", "strategy_svc/src", "optimization_svc/src"):
    path = str(ROOT / part)
    if path not in sys.path:
        sys.path.insert(0, path)

from platform_svc.testing import configure, prepare  # noqa: E402

THRESHOLD_ENV = ("DEFAULT_WINDOW_DAYS", "DEFAULT_HORIZON_DAYS", "MAX_STEP_SIZE_PCT", "PACING_BAND_LOW_PCT",
                 "PACING_BAND_HIGH_PCT", "KPI_GOOD_INDEX", "TRACKING_BREAK_MIN_CLICKS", "KPI_DEFINITIONS_FILE")
for _name in THRESHOLD_ENV:
    os.environ.pop(_name, None)
os.environ.setdefault("CAMPAIGN_FOLDERS_ROOT", str(ROOT / "localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets"))
configure()
prepare()

from optimization_svc.analytics.analysis import analyse  # noqa: E402
from optimization_svc.analytics.pivots import pivot_channel, pivot_day, pivot_line_item  # noqa: E402
from optimization_svc.ingest.daily_file import parse_daily  # noqa: E402
from platform_svc.services.brief import parse_brief  # noqa: E402
from platform_svc.common.settings import Settings  # noqa: E402

DATA_ROOT = Path(os.environ.get("CAMPAIGN_FOLDERS_ROOT", ROOT / "localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets"))
FIXTURES_DIR = ROOT / "optimization_svc/fixtures"
DS01_USE_CASE = "optimization_ds01_northwind_us_awareness"
DS02_USE_CASE = "optimization_ds02_lumora_uk_conversion"


@pytest.fixture(scope="session")
def pack_root() -> Path:
    if not DATA_ROOT.exists():
        pytest.skip("the CH031 campaign folders are not on this machine; dataset tests are skipped")
    return DATA_ROOT


@pytest.fixture(scope="session")
def expected_ds01() -> dict:
    return json.loads((FIXTURES_DIR / "ds01_daily_summary.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def expected_ds02() -> dict:
    return json.loads((FIXTURES_DIR / "ds02_daily_summary.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def analyse_pack(pack_root):
    """Parse a dataset from the pack and run the analysis. Takes a fixture dict (daily_file, reference_brief)."""

    def run(expected: dict, window_days: int = 15, horizon_days: int = 15) -> dict:
        daily_bytes = (pack_root / expected["daily_file"]).read_bytes()
        brief = parse_brief((pack_root / expected["reference_brief"]).read_bytes())
        daily = parse_daily(daily_bytes)
        rows = daily["rows"]
        result = analyse(rows, brief, window_days, horizon_days, Settings(), Path(expected["daily_file"]).name,
                         daily["footer_rows_skipped"])
        return {"rows": rows, "brief": brief, "daily": daily, "result": result,
                "line_items": pivot_line_item(rows), "days": pivot_day(rows), "channels": pivot_channel(rows)}

    return run
