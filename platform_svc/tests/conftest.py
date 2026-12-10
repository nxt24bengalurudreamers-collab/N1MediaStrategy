"""Platform tests: one temporary database and object store; machine settings are ignored."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for part in ("platform_svc/src", "strategy_svc/src", "optimization_svc/src"):
    sys.path.insert(0, str(ROOT / part))

from platform_svc.testing import configure, prepare  # noqa: E402

configure()
prepare()
