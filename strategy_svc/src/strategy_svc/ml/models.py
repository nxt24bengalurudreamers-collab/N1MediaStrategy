"""The three timing models, trained once per data file and kept in memory.

- lightgbm: gradient-boosted trees (falls back to scikit-learn HistGradientBoosting if LightGBM is not installed).
- random_forest: bagged trees; robust on small data, the spread across trees is a free uncertainty signal.
- neural_net: a small multilayer perceptron (two hidden layers) on one-hot categories and scaled numbers.

All three learn log(kpi_index), because the effects multiply; predictions are turned back with exp.

Each is scored on a seeded holdout (MAE and R squared) before it is refitted on all rows. The ensemble is the plain
mean of the models that are switched on (ML_TIMING_MODELS).
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import joblib
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from ..services.config import resolve
from .schema import CATEGORICAL, DATASET_VERSION, NUMERIC, TARGET, to_features

log = logging.getLogger(__name__)

LABELS = {"lightgbm": "LightGBM (gradient-boosted trees)", "random_forest": "Random forest (bagged trees)",
          "neural_net": "Neural network (MLP 64-32, L2 0.3)"}


def _lightgbm(seed: int):
    try:
        from lightgbm import LGBMRegressor
        model = LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=10,
                              subsample=0.9, subsample_freq=1, colsample_bytree=0.9, random_state=seed, verbose=-1,
                              n_jobs=1)
        engine = "lightgbm"
    except ImportError:
        from sklearn.ensemble import HistGradientBoostingRegressor
        model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=seed)
        engine = "sklearn_hist_gradient_boosting"
    prep = ColumnTransformer([("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1),
                               CATEGORICAL), ("num", "passthrough", NUMERIC)])
    return Pipeline([("prep", prep), ("model", model)]), engine


def _random_forest(seed: int):
    prep = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
                              ("num", "passthrough", NUMERIC)])
    model = RandomForestRegressor(n_estimators=80, min_samples_leaf=3, max_features=0.5, random_state=seed, n_jobs=1)
    return Pipeline([("prep", prep), ("model", model)]), "sklearn_random_forest"


def _neural_net(seed: int):
    prep = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
                              ("num", StandardScaler(), NUMERIC)])
    model = MLPRegressor(hidden_layer_sizes=(64, 32), alpha=0.3, learning_rate_init=1e-3, max_iter=400,
                         random_state=seed)
    return Pipeline([("prep", prep), ("model", model)]), "sklearn_mlp"


def _log_target(builder):
    def build(seed: int):
        pipe, engine = builder(seed)
        return TransformedTargetRegressor(regressor=pipe, func=np.log, inverse_func=np.exp, check_inverse=False), engine
    return build


BUILDERS = {"lightgbm": _log_target(_lightgbm), "random_forest": _log_target(_random_forest),
            "neural_net": _log_target(_neural_net)}


@dataclass
class TrainedModels:
    models: dict          # name -> fitted pipeline
    card: dict            # dataset, rows, metrics per model, train seconds


def _train(path: Path, names: tuple[str, ...], seed: int, holdout: float) -> TrainedModels:
    import warnings
    warnings.filterwarnings("ignore", message=".*Maximum iterations.*")
    started = time.perf_counter()
    frame = pd.read_csv(path)
    x, y = to_features(frame), frame[TARGET].astype(float)
    x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=holdout, random_state=seed)
    fitted, metrics = {}, {}
    holdout_preds = []
    for name in names:
        if name not in BUILDERS:
            continue
        t0 = time.perf_counter()
        pipe, engine = BUILDERS[name](seed)
        pipe.fit(x_train, y_train)
        pred = pipe.predict(x_test)
        holdout_preds.append(pred)
        metrics[name] = {"label": LABELS[name], "engine": engine, "holdout_mae": round(float(mean_absolute_error(
            y_test, pred)), 4), "holdout_r2": round(float(r2_score(y_test, pred)), 3)}
        final, _ = BUILDERS[name](seed)
        final.fit(x, y)
        fitted[name] = final
        metrics[name]["train_seconds"] = round(time.perf_counter() - t0, 2)
    if not fitted:
        raise ValueError("ML_TIMING_MODELS names no known model")
    ensemble = np.mean(holdout_preds, axis=0)
    card = {"dataset_version": DATASET_VERSION, "data_file": path.name, "rows": int(len(frame)),
            "train_rows": int(len(x_train)), "holdout_rows": int(len(x_test)), "target": TARGET,
            "features": list(x.columns), "models": metrics,
            "ensemble": {"holdout_mae": round(float(mean_absolute_error(y_test, ensemble)), 4),
                         "holdout_r2": round(float(r2_score(y_test, ensemble)), 3)},
            "baseline_mae_predict_mean": round(float(mean_absolute_error(y_test, np.full(len(y_test),
                                                                                      y_train.mean()))), 4),
            "train_seconds": round(time.perf_counter() - started, 2)}
    return TrainedModels(fitted, card)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


_LOCK = threading.Lock()
_MEMORY: dict[tuple, TrainedModels] = {}


def trained(path: Path, names: tuple[str, ...], seed: int, holdout: float, model_dir: str | None = None
            ) -> TrainedModels:
    """Fitted models for this data file: from memory, else from the saved bundle, else trained now and saved."""
    with _LOCK:
        sha = _sha(path)
        key = (sha, names, seed, holdout)
        if key in _MEMORY:
            return _MEMORY[key]
        bundle_file = None
        if model_dir:
            tag = hashlib.sha256(repr(key).encode()).hexdigest()[:16]
            bundle_file = resolve(model_dir) / f"ml_timing_models_{tag}.joblib"
            if bundle_file.exists():
                try:
                    _MEMORY[key] = joblib.load(bundle_file)
                    _MEMORY[key].card["loaded_from"] = bundle_file.name
                    return _MEMORY[key]
                except Exception:  # a corrupt or incompatible bundle is retrained
                    log.warning("ML bundle %s could not be loaded; retraining", bundle_file.name)
        result = _train(path, names, seed, holdout)
        result.card["data_sha256"] = sha
        if bundle_file is not None:
            bundle_file.parent.mkdir(parents=True, exist_ok=True)
            joblib.dump(result, bundle_file)
            result.card["saved_to"] = bundle_file.name
        _MEMORY[key] = result
        return result
