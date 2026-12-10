"""End-to-end tests: one temporary database and object store for all four containers' apps."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for part in ("platform_svc/src", "strategy_svc/src", "optimization_svc/src"):
    sys.path.insert(0, str(ROOT / part))

from platform_svc.testing import configure, prepare  # noqa: E402

import os
os.environ.setdefault("CAMPAIGN_FOLDERS_ROOT", str(ROOT / "localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets"))
configure()
prepare()
