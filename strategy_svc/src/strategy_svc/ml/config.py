"""ML timing settings from environment variables (doc/architecture/21_ml_timing_forecast_v1.md section 9)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..services.config import _env


def _flag(name: str, default: str) -> bool:
    return _env(name, default).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class MLConfig:
    enabled: bool = field(default_factory=lambda: _flag("ML_TIMING_ENABLED", "true"))
    data_file: str = field(default_factory=lambda: _env("ML_TIMING_DATA_FILE",
                                                        "strategy_svc/data/ml_timing_history_v1.csv"))
    model_dir: str = field(default_factory=lambda: _env("ML_TIMING_MODEL_DIR", "localOnly/strategy_svc/ml_models"))
    models: tuple[str, ...] = field(default_factory=lambda: tuple(
        m.strip().lower() for m in _env("ML_TIMING_MODELS", "lightgbm,random_forest,neural_net").split(",")
        if m.strip()))
    seed: int = field(default_factory=lambda: int(_env("ML_TIMING_SEED", "42")))
    holdout_share: float = field(default_factory=lambda: float(_env("ML_TIMING_HOLDOUT_SHARE", "0.2")))
    shift_max_days: int = field(default_factory=lambda: int(_env("ML_START_SHIFT_MAX_DAYS", "14")))
    min_uplift_pct: float = field(default_factory=lambda: float(_env("ML_MIN_UPLIFT_PCT", "2")))
    shift_penalty_pct_per_day: float = field(default_factory=lambda: float(
        _env("ML_SHIFT_PENALTY_PCT_PER_DAY", "0.1")))
    segment_samples: int = field(default_factory=lambda: int(_env("ML_SEGMENT_SAMPLES", "48")))
    timeout_seconds: float = field(default_factory=lambda: float(_env("ML_FORECAST_TIMEOUT_SECONDS", "10")))


def ml_config() -> MLConfig:
    return MLConfig()
