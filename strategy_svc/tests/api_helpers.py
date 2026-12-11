"""Helpers shared by the strategy tests: demo pack paths, sign-in, upload, start a run and wait for it."""
from __future__ import annotations

import time
from pathlib import Path

from platform_svc.common.settings import PROJECT_ROOT
from platform_svc.testing import TEST_ENV

PACK = PROJECT_ROOT / "localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets"
_PACK = "DS01_NorthwindSnacks_US_Awareness_simplified"
SIMPLIFIED = next((p for p in (PROJECT_ROOT / "localOnly/general/inputs/CH031_DV360_Synthetic_Datasets" / _PACK,
                               PROJECT_ROOT / "localOnly/general/inputs" / _PACK) if p.exists()),
                  PROJECT_ROOT / "localOnly/general/inputs" / _PACK)
DS01_BRIEF = SIMPLIFIED / "00_Media_Brief_IO.xlsx"
DS02_BRIEF = PACK / "DS02_LumoraSkincare_UK_Conversion/00_Media_Brief_IO.xlsx"
DS01_CASE = "strategy_ds01_northwind_us_awareness"
DS02_CASE = "strategy_ds02_lumora_uk_conversion"
TERMINAL = ("succeeded", "needs_review", "failed")


def sign_in(platform_client, username: str, password_env: str) -> dict:
    """Headers for a signed-in user. The password comes from the test environment (platform_svc.testing)."""
    r = platform_client.post("/api/platform/v1/auth/login",
                             json={"username": username, "password": TEST_ENV[password_env]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def upload_brief(platform_client, headers: dict, path: Path, use_case_id: str) -> str:
    with path.open("rb") as handle:
        r = platform_client.post("/api/platform/v1/uploads", headers=headers,
                                 files={"file": (path.name, handle, "application/octet-stream")},
                                 data={"use_case_id": use_case_id})
    assert r.status_code == 201, r.text
    return r.json()["upload_id"]


def start_run(strategy_client, headers: dict, upload_id: str, use_case_id: str) -> str:
    r = strategy_client.post("/api/strategy/v1/runs", headers=headers,
                             json={"upload_id": upload_id, "use_case_id": use_case_id})
    assert r.status_code == 202, r.text
    return r.json()["run_id"]


def wait_for_run(strategy_client, headers: dict, run_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = strategy_client.get(f"/api/strategy/v1/runs/{run_id}", headers=headers).json()
        if run["status"] in TERMINAL:
            return run
        time.sleep(0.2)
    raise AssertionError(f"run {run_id} did not finish within {timeout} seconds")
