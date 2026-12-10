"""Test setup for strategy_svc: the three service packages on the path, one isolated database, the mock LLM.

Run from the repository root:
    .venv\\Scripts\\python.exe -m pytest strategy_svc/tests -q -W ignore
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for part in ("platform_svc/src", "strategy_svc/src", "optimization_svc/src"):
    sys.path.insert(0, str(ROOT / part))

from platform_svc.testing import configure, prepare  # noqa: E402

configure()
prepare()
