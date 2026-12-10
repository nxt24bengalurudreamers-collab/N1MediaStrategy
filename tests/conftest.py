"""Test environment: an isolated database and object store per test session, the mock LLM, and fast password hashing.

Run from the repository root:
    .venv\\Scripts\\python.exe -m pytest tests -q
The PYTHONPATH entries are added here so that the three service packages import as in the running app.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for part in ("platform_svc/src", "strategy_svc/src", "optimization_svc/src"):
    sys.path.insert(0, str(ROOT / part))

_TMP = Path(tempfile.mkdtemp(prefix="media_engine_tests_"))
# Forced, not defaulted: a machine-level DATABASE_URL must never be used by the tests.
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["OBJECT_STORE_BASE_URI"] = str(_TMP / "store")
os.environ.pop("OBJECT_STORE_ENDPOINT", None)
os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_FALLBACK_PROVIDER"] = "none"
os.environ["AUTH_PBKDF2_ITERATIONS"] = "1000"
os.environ["PII_SCAN_ON_UPLOAD"] = "true"
# Seed passwords exist only in the test process. They are not written to any file.
for name, value in {
    "SEED_PASSWORD_ADMIN": "test-admin-password-1",
    "SEED_PASSWORD_NIKE_ADMIN": "test-nike-admin-pw-1",
    "SEED_PASSWORD_NIKE_PLANNER": "test-nike-planner-1",
    "SEED_PASSWORD_TARGET_ADMIN": "test-target-admin-pw-1",
    "SEED_PASSWORD_TARGET_PLANNER": "test-target-planner-1",
}.items():
    os.environ.setdefault(name, value)
