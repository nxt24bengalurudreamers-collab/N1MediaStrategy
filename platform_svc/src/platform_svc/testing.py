"""Test helpers: every service points at one temporary database and object store. Machine-level settings are ignored.

Used by the conftest.py of each container:
    from platform_svc.testing import configure, prepare
    configure(); prepare()
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from platform_svc.common.db import reset_engines
from platform_svc.common.settings import PROJECT_ROOT, reset_settings

SRC_DIRS = ("platform_svc/src", "strategy_svc/src", "optimization_svc/src")
TEST_ENV = {
    "SEED_PASSWORD_ADMIN": "test-admin-password-1",
    "SEED_PASSWORD_NIKE_ADMIN": "test-nike-admin-pw-1",
    "SEED_PASSWORD_NIKE_PLANNER": "test-nike-planner-1",
    "SEED_PASSWORD_TARGET_ADMIN": "test-target-admin-pw-1",
    "SEED_PASSWORD_TARGET_PLANNER": "test-target-planner-1",
}


def configure(tmp_root: Path | None = None) -> Path:
    for part in SRC_DIRS:
        path = str(PROJECT_ROOT / part)
        if path not in sys.path:
            sys.path.insert(0, path)
    root = tmp_root or Path(tempfile.mkdtemp(prefix="media_engine_tests_"))
    # Forced, not defaulted: a machine-level DATABASE_URL must never be used by the tests.
    os.environ["DATABASE_URL"] = f"sqlite:///{(root / 'test.db').as_posix()}"
    os.environ["OBJECT_STORE_BASE_URI"] = str(root / "store")
    os.environ.pop("OBJECT_STORE_ENDPOINT", None)
    os.environ["LLM_PROVIDER"] = "mock"
    os.environ["LLM_FALLBACK_PROVIDER"] = "none"
    os.environ["AUTH_PBKDF2_ITERATIONS"] = "1000"
    os.environ["PII_SCAN_ON_UPLOAD"] = "true"
    os.environ.update(TEST_ENV)
    reset_settings()
    reset_engines()
    return root


def prepare() -> dict:
    from platform_svc.services.bootstrap import prepare as run_bootstrap
    return run_bootstrap()
