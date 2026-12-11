"""Write the synthetic ML timing history (doc/architecture/21_ml_timing_forecast_v1.md section 3).

Run from the repository root:
    .venv\\Scripts\\python.exe strategy_svc\\tools\\build_ml_timing_history.py [--rows 1000] [--seed 42]

Same seed, same file. Prints the model card (holdout metrics and train time) after writing.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for part in ("platform_svc/src", "strategy_svc/src"):
    sys.path.insert(0, str(ROOT / part))

from strategy_svc.ml.models import trained  # noqa: E402
from strategy_svc.ml.synthetic import generate  # noqa: E402

DEFAULT_OUT = ROOT / "strategy_svc" / "data" / "ml_timing_history_v1.csv"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--start", default="2023-01-01", help="first possible campaign start")
    parser.add_argument("--years", type=int, default=3)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    a = parser.parse_args()
    frame = generate(a.rows, a.seed, date.fromisoformat(a.start), a.years)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out, index=False)
    print(f"wrote {len(frame)} rows x {len(frame.columns)} columns to {out}")
    card = trained(out, ("lightgbm", "random_forest", "neural_net"), a.seed, 0.2).card
    print(json.dumps({k: card[k] for k in ("rows", "models", "ensemble", "baseline_mae_predict_mean",
                                           "train_seconds")}, indent=2))


if __name__ == "__main__":
    main()
