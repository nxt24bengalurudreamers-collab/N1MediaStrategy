"""Shared set-up for the optimization v1 tests.

Puts the source folders on sys.path, then calls the platform test helper: one temporary SQLite file and one
temporary object store for every service in the run, LLM provider mock, and the platform bootstrap (migrations,
seed users). The campaign folders root is the simplified v1 test pack (DS01 simplified: brief, SDF IO and line items,
creative, device and geography). Dataset tests skip cleanly when the pack is not on this machine.
"""
from __future__ import annotations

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

for _name in ("DEFAULT_WINDOW_DAYS", "DEFAULT_HORIZON_DAYS", "MAX_STEP_SIZE_PCT", "PACING_BAND_LOW_PCT",
              "PACING_BAND_HIGH_PCT", "KPI_GOOD_INDEX"):
    os.environ.pop(_name, None)
for _name in [k for k in os.environ if k.startswith("OPTIMIZATION_") and k != "OPTIMIZATION_PORT"]:
    os.environ.pop(_name, None)
DATA_ROOT = ROOT / "localOnly/general/inputs/CH031_DV360_Synthetic_Datasets"
os.environ["CAMPAIGN_FOLDERS_ROOT"] = str(DATA_ROOT)
configure()
prepare()

DS01 = DATA_ROOT / "DS01_NorthwindSnacks_US_Awareness_simplified"


@pytest.fixture(scope="session")
def ds01_folder() -> Path:
    if not DS01.exists():
        pytest.skip("the simplified DS01 campaign folder is not on this machine; dataset tests are skipped")
    return DS01


@pytest.fixture(scope="session")
def pack_root(ds01_folder) -> Path:
    return DATA_ROOT


@pytest.fixture(scope="session")
def ds01_inputs(ds01_folder):
    """Brief, pivots, line item and day pivots and the analysis to date for DS01 simplified."""
    from optimization_svc.analytics.kpis import load_kpi_defs
    from optimization_svc.analytics.pacing import analyse_to_date
    from optimization_svc.analytics.pivots import (daily_pivot, dimension_highlights, dimension_pivot,
                                                   line_item_pivot)
    from optimization_svc.config import optimization_config
    from optimization_svc.ingest.campaign_folder import (SDF_LI_FIELDS, find_file, read_brief, read_csv_table,
                                                         sdf_settings)
    from platform_svc.common.settings import Settings

    cfg = optimization_config()
    defs = load_kpi_defs(cfg.pivot_kpis_file)
    brief, _, _ = read_brief(ds01_folder)
    frames = {}
    for dim, pattern in cfg.dimension_files.items():
        path = find_file(ds01_folder, pattern)
        frames[dim] = (path.name, read_csv_table(path.read_bytes(), path.name)[0])
    cols = {d: [c.strip() for c in v.split("|")] for d, v in cfg.dimension_columns.items()}
    pivots = {d: dimension_pivot(d, n, f, cols[d], defs) for d, (n, f) in frames.items()}
    src = frames["creative"][1]
    li, day, day_li = line_item_pivot(src, defs), daily_pivot(src, defs), daily_pivot(src, defs, by_line_item=True)
    sdf_path = find_file(ds01_folder, cfg.sdf_li_pattern)
    sdf = sdf_settings(read_csv_table(sdf_path.read_bytes())[0], "Line Item Id", SDF_LI_FIELDS)
    analysis = analyse_to_date(brief, li, day, day_li, sdf, defs, cfg, Settings())
    return {"cfg": cfg, "defs": defs, "brief": brief, "frames": frames, "pivots": pivots, "line_items": li,
            "days": day, "analysis": analysis, "highlights": dimension_highlights(pivots)}
