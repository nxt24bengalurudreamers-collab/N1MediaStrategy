"""Timing forecast: score start dates near the planned start, and rank segments (the ML tool's body).

Inputs come from the brief (domain, subdomain, objective, market, flight start, flight days). Steps:
1. Build a fixed, seeded grid of delivery segments for the nine insertion orders (channel x stage).
2. For every candidate start within +/- ML_START_SHIFT_MAX_DAYS of the planned start, predict the KPI index of the
   grid with each model; the ensemble is the mean.
3. Pick the best start after a small penalty per day of shift, so a far date must earn its distance. Recommend a
   shift only if the raw uplift over the planned start is at least ML_MIN_UPLIFT_PCT; otherwise keep the date.
4. At the recommended start, vary one dimension at a time (day of week, daypart, device, gender, age band,
   geography, creative format, audience type) and rank its values.
Every number here is a projection from synthetic history, never an observed result.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from ..services.config import resolve
from .config import MLConfig
from .models import trained
from .schema import (AGE_BANDS, AUDIENCES, CHANNELS, CREATIVES, DATASET_VERSION, DAYPARTS, DAYS, DEVICES, DOMAINS,
                     GENDERS, GEO_REGIONS, MARKETS, OBJECTIVES, STAGES, to_features)

SEGMENT_DIMENSIONS = {"day_of_week": DAYS, "daypart": DAYPARTS, "device": DEVICES, "gender": GENDERS,
                      "age_band": AGE_BANDS, "geo_region": GEO_REGIONS, "creative_format": CREATIVES,
                      "audience_type": AUDIENCES}


class ForecastInputError(ValueError):
    pass


def _match(value, options) -> tuple[str | None, bool]:
    """Case-insensitive match to a known category. Returns (value, known)."""
    text = str(value or "").strip()
    for option in options:
        if text.lower() == option.lower():
            return option, True
    return (text or None), False


def _as_date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return date.fromisoformat(value.strip()[:10])
    return None


def normalise_inputs(args: dict) -> dict:
    """Tool arguments to clean inputs. Raises ForecastInputError for a missing date or domain."""
    start = _as_date(args.get("flight_start"))
    if start is None:
        raise ForecastInputError("flight_start (YYYY-MM-DD) is required")
    end = _as_date(args.get("flight_end"))
    days = args.get("flight_days")
    days = int(days) if isinstance(days, (int, float)) and days > 0 else ((end - start).days + 1 if end else 30)
    domain, domain_known = _match(args.get("domain"), DOMAINS)
    if not domain:
        raise ForecastInputError("domain is required")
    subdomain, sub_known = _match(args.get("subdomain"), DOMAINS.get(domain, []))
    if not sub_known:
        subdomain = DOMAINS[domain][0] if domain_known else (subdomain or "unknown")
    objective, _ = _match(args.get("objective"), OBJECTIVES)
    market, market_known = _match(args.get("market"), MARKETS)
    channels = [c for c in (args.get("channels") or CHANNELS) if c in CHANNELS] or list(CHANNELS)
    stages = [s for s in (args.get("stages") or STAGES) if s in STAGES] or list(STAGES)
    return {"domain": domain, "domain_known": domain_known, "subdomain": subdomain,
            "subdomain_from_brief": sub_known, "objective": objective or "Awareness", "market": market or "US",
            "market_known": market_known, "flight_start": start, "flight_days": days, "channels": channels,
            "stages": stages}


def _grid(inp: dict, samples: int, seed: int) -> pd.DataFrame:
    """Seeded sample of delivery segments for every insertion order (no start date yet)."""
    rng = np.random.default_rng(seed)
    rows = []
    for channel in inp["channels"]:
        for stage in inp["stages"]:
            for _ in range(samples):
                rows.append({"domain": inp["domain"], "subdomain": inp["subdomain"], "objective": inp["objective"],
                             "market": inp["market"], "channel": channel, "funnel_stage": stage,
                             "flight_days": inp["flight_days"], "daily_budget_usd": 1500.0,
                             **{dim: values[rng.integers(len(values))]
                                for dim, values in SEGMENT_DIMENSIONS.items()}})
    return pd.DataFrame(rows)


def _predict(models: dict, frame: pd.DataFrame) -> dict[str, np.ndarray]:
    x = to_features(frame)
    return {name: np.asarray(model.predict(x), dtype=float) for name, model in models.items()}


def _date_curve(models: dict, grid: pd.DataFrame, starts: list[date]) -> dict[str, np.ndarray]:
    """Mean KPI index per candidate start, per model (one predict call per model over all dates)."""
    block = len(grid)
    frame = pd.concat([grid.assign(start_date=d.isoformat()) for d in starts], ignore_index=True)
    preds = _predict(models, frame)
    return {name: p.reshape(len(starts), block).mean(axis=1) for name, p in preds.items()}


def _segment_ranks(models: dict, grid: pd.DataFrame, start: date) -> dict:
    base = grid.assign(start_date=start.isoformat())
    parts, keys = [], []
    for dim, values in SEGMENT_DIMENSIONS.items():
        for value in values:
            parts.append(base.assign(**{dim: value}))
            keys.append((dim, value))
    preds = _predict(models, pd.concat(parts, ignore_index=True))
    ensemble = np.mean(list(preds.values()), axis=0).reshape(len(keys), len(base)).mean(axis=1)
    out: dict[str, list[dict]] = {}
    for (dim, value), score in zip(keys, ensemble):
        out.setdefault(dim, []).append({"value": value, "kpi_index": round(float(score), 4)})
    for dim, items in out.items():
        mean = np.mean([i["kpi_index"] for i in items])
        for item in items:
            item["vs_average_pct"] = round((item["kpi_index"] / mean - 1) * 100, 1)
        items.sort(key=lambda i: i["kpi_index"], reverse=True)
    return out


def _best(curve: np.ndarray, starts: list[date], planned: date, penalty: float) -> int:
    adjusted = [v * (1 - penalty * abs((d - planned).days) / 100) for v, d in zip(curve, starts)]
    return int(np.argmax(adjusted))


def _direction(shift: int) -> str:
    return "keep" if shift == 0 else ("earlier" if shift < 0 else "later")


def forecast(args: dict, cfg: MLConfig) -> dict:
    """Run the timing forecast. Returns the four-layer result. Raises ForecastInputError on bad inputs."""
    t0 = time.perf_counter()
    inp = normalise_inputs(args)
    path = resolve(cfg.data_file)
    if not path.exists():
        raise FileNotFoundError("the ML history file set in ML_TIMING_DATA_FILE was not found")
    bundle = trained(path, cfg.models, cfg.seed, cfg.holdout_share, cfg.model_dir)
    t_train = time.perf_counter()

    planned = inp["flight_start"]
    starts = [planned + timedelta(days=k) for k in range(-cfg.shift_max_days, cfg.shift_max_days + 1)]
    grid = _grid(inp, cfg.segment_samples, cfg.seed)
    curves = _date_curve(bundle.models, grid, starts)
    ensemble = np.mean(list(curves.values()), axis=0)
    i_planned = starts.index(planned)
    i_best = _best(ensemble, starts, planned, cfg.shift_penalty_pct_per_day)
    uplift = (ensemble[i_best] / ensemble[i_planned] - 1) * 100
    shift = (starts[i_best] - planned).days if uplift >= cfg.min_uplift_pct else 0
    recommended = planned + timedelta(days=shift)

    per_model = {}
    for name, curve in curves.items():
        j = _best(curve, starts, planned, cfg.shift_penalty_pct_per_day)
        model_uplift = (curve[j] / curve[i_planned] - 1) * 100
        model_shift = (starts[j] - planned).days if model_uplift >= cfg.min_uplift_pct else 0
        per_model[name] = {"label": bundle.card["models"][name]["label"],
                           "best_start": (planned + timedelta(days=model_shift)).isoformat(),
                           "shift_days": model_shift, "uplift_pct": round(float(model_uplift), 1),
                           "kpi_index_planned": round(float(curve[i_planned]), 4)}
    directions = {_direction(m["shift_days"]) for m in per_model.values()}
    agree = len(directions) == 1
    spread = float(np.mean(np.std(np.vstack(list(curves.values())), axis=0))) if len(curves) > 1 else 0.0

    segments = _segment_ranks(bundle.models, grid, recommended)
    t_done = time.perf_counter()

    r2 = bundle.card["ensemble"]["holdout_r2"]
    confidence = ("high" if r2 >= 0.6 and agree and inp["domain_known"] else
                  "medium" if r2 >= 0.4 and inp["domain_known"] else "low")
    end = recommended + timedelta(days=inp["flight_days"] - 1)
    top = {dim: [i["value"] for i in items[:2]] for dim, items in segments.items()}
    avoid = {dim: items[-1]["value"] for dim, items in segments.items()}
    curve_rows = [{"start": d.isoformat(), "shift_days": (d - planned).days,
                   "kpi_index": round(float(ensemble[k]), 4),
                   **{name: round(float(c[k]), 4) for name, c in curves.items()}} for k, d in enumerate(starts)]

    return {
        "tool": "ml_timing_forecast",
        "tool_version": "v1",
        "status": "ok",
        "inputs": {**{k: (v.isoformat() if isinstance(v, date) else v) for k, v in inp.items()}},
        "layers": {
            "observed": {
                "dataset_version": DATASET_VERSION, "data_file": bundle.card["data_file"],
                "rows": bundle.card["rows"], "data_kind": "synthetic history (fictional, no client data)",
                "brief_inputs": {"domain": inp["domain"], "subdomain": inp["subdomain"],
                                 "objective": inp["objective"], "market": inp["market"],
                                 "flight_start": planned.isoformat(), "flight_days": inp["flight_days"]},
                "matched_known_categories": {"domain": inp["domain_known"],
                                             "subdomain": inp["subdomain_from_brief"],
                                             "market": inp["market_known"]},
            },
            "analysed": {
                "models": bundle.card["models"], "ensemble_holdout": bundle.card["ensemble"],
                "baseline_mae_predict_mean": bundle.card["baseline_mae_predict_mean"],
                "start_date_window_days": cfg.shift_max_days,
                "kpi_index_planned_start": round(float(ensemble[i_planned]), 4),
                "kpi_index_best_start": round(float(ensemble[i_best]), 4),
                "per_model": per_model, "models_agree_on_direction": agree,
                "model_spread_kpi_index": round(spread, 4),
                "start_curve": curve_rows, "segments": segments,
            },
            "proposed": {
                "recommended_start": recommended.isoformat(), "recommended_end": end.isoformat(),
                "shift_days": shift, "direction": _direction(shift),
                "projected_uplift_pct": round(float(uplift), 1) if shift else 0.0,
                "best_days_of_week": top["day_of_week"], "best_dayparts": top["daypart"],
                "best_devices": top["device"], "best_gender": top["gender"][0], "best_age_bands": top["age_band"],
                "best_geo_regions": top["geo_region"], "best_creative_formats": top["creative_format"],
                "best_audience_types": top["audience_type"], "weakest": avoid,
            },
            "justified": {
                "reasoning": [
                    f"Three models scored {len(starts)} start dates within {cfg.shift_max_days} days of "
                    f"{planned.isoformat()} for {inp['domain']} / {inp['subdomain']} ({inp['objective']}, "
                    f"{inp['market']}).",
                    (f"The ensemble projects a KPI index {uplift:+.1f}% higher when the flight starts on "
                     f"{recommended.isoformat()} ({abs(shift)} days {_direction(shift)})." if shift else
                     f"No start within the window beats the planned start by {cfg.min_uplift_pct}% or more "
                     f"(best found {uplift:+.1f}%), so the planned date is kept."),
                    f"The models {'agree' if agree else 'do not agree'} on the direction of the shift "
                    f"({', '.join(f'{m}: {p['shift_days']:+d}d' for m, p in per_model.items())}).",
                ],
                "assumptions": [
                    "ASSUMPTION: the synthetic history reflects this domain's seasonality; it is not client data.",
                    "ASSUMPTION: segment effects are read one dimension at a time at the recommended start.",
                    f"ASSUMPTION: each day of shift costs {cfg.shift_penalty_pct_per_day}% of score, so far dates "
                    "must earn their distance.",
                ],
                "confidence": confidence,
                "confidence_basis": f"ensemble holdout R2 {r2}; models agree: {agree}; domain known: "
                                    f"{inp['domain_known']}",
                "risks": ["Projected, not observed: validate against real delivery before relying on it.",
                          "A shift may clash with fixed client dates (launch, retail events, creative readiness)."],
                "what_would_change": ["Real campaign history for this domain and market.",
                                      "A fixed launch date in the brief (then only segments apply)."],
            },
        },
        "timing_ms": {"train_or_cache": round((t_train - t0) * 1000), "score": round((t_done - t_train) * 1000),
                      "total": round((t_done - t0) * 1000)},
    }
