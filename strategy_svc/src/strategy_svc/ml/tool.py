"""The ML timing forecast as a tool.

V1 calls it as a fixed step of the strategy pipeline (decision D-097): code builds the arguments from the brief, runs
the tool in parallel with the playbook and memory load, and puts the result into the model's payload. TOOL_SPEC is
the same function in the OpenAI-compatible tool format, ready for a later version where the model asks for it.
The tool never raises into the pipeline: any failure or a run past ML_FORECAST_TIMEOUT_SECONDS returns a
`status: unavailable` result and the plan goes ahead without it.
"""
from __future__ import annotations

import logging
import re
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from ..ingest.profile import _value_for
from .config import MLConfig, ml_config
from .forecast import ForecastInputError, forecast

log = logging.getLogger(__name__)

TOOL_NAME = "ml_timing_forecast"
TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": "Forecast the KPI index of a campaign by start date (within a few days of the planned start), "
                       "day of week, daypart, device, gender, age band, geography, creative format and audience "
                       "type, using three ML models trained on campaign history. Returns observed, analysed, "
                       "proposed and justified layers. Projections only.",
        "parameters": {
            "type": "object",
            "properties": {
                "domain": {"type": "string", "description": "Vertical, for example FMCG"},
                "subdomain": {"type": "string", "description": "Sub-vertical, for example Snacks"},
                "objective": {"type": "string", "enum": ["Awareness", "Consideration", "Conversion", "Lead gen",
                                                         "App installs"]},
                "market": {"type": "string", "description": "Country code, for example US"},
                "flight_start": {"type": "string", "format": "date"},
                "flight_end": {"type": "string", "format": "date"},
                "flight_days": {"type": "integer", "minimum": 1},
                "channels": {"type": "array", "items": {"type": "string", "enum": ["search", "social",
                                                                                   "programmatic"]}},
                "stages": {"type": "array", "items": {"type": "string", "enum": ["awareness", "consideration",
                                                                                 "conversion"]}},
            },
            "required": ["domain", "flight_start"],
        },
    },
}

DATE_LABELS = {
    "flight_start": r"\b(flight|campaign)\s+start\b|\bstart\s+date\b|\blaunch\s+date\b",
    "flight_end": r"\b(flight|campaign)\s+end\b|\bend\s+date\b",
    "flight_days": r"\bflight\s+days\b(?!\s+elapsed)|\bduration\b",
}

_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ml-timing")


def args_from_brief(profile: dict, brief) -> dict:
    """Tool arguments from the code-read profile plus the flight cells of the brief. Keeps the cell of each date."""
    args = {k: profile.get(k) for k in ("domain", "subdomain", "objective", "market")}
    sources = {}
    for sheet in brief.sheets:
        for address, value in sheet.cells.items():
            if not isinstance(value, str) or len(value) > 60:
                continue
            for name, pattern in DATE_LABELS.items():
                if name in args or not re.search(pattern, value.lower()):
                    continue
                found, at = _value_for(sheet, address, name == "flight_days")
                if found is not None:
                    args[name] = found.isoformat()[:10] if hasattr(found, "isoformat") else found
                    sources[name] = f"{sheet.name}!{at}"
    args["sources"] = sources
    return args


def unavailable(reason: str, args: dict | None = None) -> dict:
    return {"tool": TOOL_NAME, "tool_version": "v1", "status": "unavailable", "reason": reason,
            "inputs": {k: v for k, v in (args or {}).items() if k != "sources"}}


def run_tool(args: dict, cfg: MLConfig | None = None) -> dict:
    """Synchronous call (API route and tests). Returns a result dict, never raises."""
    cfg = cfg or ml_config()
    if not cfg.enabled:
        return unavailable("ML_TIMING_ENABLED is false", args)
    try:
        result = forecast({k: v for k, v in args.items() if k != "sources"}, cfg)
    except ForecastInputError as exc:
        return unavailable(f"input: {exc}", args)
    except Exception as exc:  # the plan must never fail because of the ML step
        log.exception("ml timing forecast failed")
        return unavailable(f"{type(exc).__name__}: {exc}", args)
    result["inputs"]["sources"] = args.get("sources", {})
    return result


def submit(args: dict, cfg: MLConfig | None = None) -> Future:
    """Start the tool in the background; read it with collect(). The timeout counts from here."""
    future = _POOL.submit(run_tool, args, cfg or ml_config())
    future.submitted_at = time.perf_counter()
    return future


def collect(future: Future, cfg: MLConfig | None = None, args: dict | None = None) -> dict:
    cfg = cfg or ml_config()
    waited = time.perf_counter() - getattr(future, "submitted_at", time.perf_counter())
    try:
        return future.result(timeout=max(0.0, cfg.timeout_seconds - waited))
    except FutureTimeout:
        return unavailable(f"took longer than ML_FORECAST_TIMEOUT_SECONDS={cfg.timeout_seconds:g}s", args)


def warm_up(cfg: MLConfig | None = None) -> Future | None:
    """Load or train the models in the background at service start, so the first run only scores."""
    cfg = cfg or ml_config()
    if not cfg.enabled:
        return None

    def _load():
        from ..services.config import resolve
        from .models import trained
        path = resolve(cfg.data_file)
        if path.exists():
            trained(path, cfg.models, cfg.seed, cfg.holdout_share, cfg.model_dir)
    return _POOL.submit(_load)


def recommendation(result: dict, model_timing: dict | None) -> dict | None:
    """The timing the plan shows: the strategy model's decision if it gave one, else the ML proposal as is."""
    if isinstance(model_timing, dict) and model_timing.get("start_date"):
        return {"source": "strategy_model_using_ml", **model_timing}
    if result.get("status") != "ok":
        return None
    p = result["layers"]["proposed"]
    return {"source": "ml_only", "start_date": p["recommended_start"], "end_date": p["recommended_end"],
            "decision": "shift" if p["shift_days"] else "keep", "shift_days": p["shift_days"],
            "days_of_week": p["best_days_of_week"], "dayparts": p["best_dayparts"], "devices": p["best_devices"],
            "geo_regions": p["best_geo_regions"],
            "justification": " ".join(result["layers"]["justified"]["reasoning"])}


def plan_section(result: dict, model_timing: dict | None) -> dict:
    """plan.timing: the ML result (projection) kept apart from the recommendation the plan adopts."""
    ml = {"status": result.get("status"), "reason": result.get("reason")}
    if result.get("status") == "ok":
        a = result["layers"]["analysed"]
        ml.update({"inputs": result["inputs"], "proposed": result["layers"]["proposed"],
                   "per_model": a["per_model"], "models": a["models"], "ensemble_holdout": a["ensemble_holdout"],
                   "models_agree_on_direction": a["models_agree_on_direction"], "start_curve": a["start_curve"],
                   "segments": a["segments"], "justified": result["layers"]["justified"],
                   "dataset_version": result["layers"]["observed"]["dataset_version"],
                   "timing_ms": result["timing_ms"]})
    return {"kind": "projection", "ml": ml, "recommendation": recommendation(result, model_timing)}


def stage_note(result: dict) -> str:
    """One line for the stage strip message."""
    if result.get("status") != "ok":
        return f"ML timing unavailable ({result.get('reason')})"
    p = result["layers"]["proposed"]
    move = (f"start {p['recommended_start']} ({p['shift_days']:+d} days, {p['projected_uplift_pct']:+.1f}%)"
            if p["shift_days"] else f"keep start {p['recommended_start']}")
    return f"ML timing: {move} in {result['timing_ms']['total'] / 1000:.1f}s"


def for_prompt(result: dict) -> dict:
    """The part of the result the strategy model reads: proposed, justified and the short analysed facts."""
    if result.get("status") != "ok":
        return {"status": result.get("status"), "reason": result.get("reason")}
    analysed = result["layers"]["analysed"]
    return {
        "status": "ok",
        "what_this_is": "Projection by three ML models (LightGBM, random forest, neural network) trained on "
                        "synthetic campaign history. Not observed performance.",
        "inputs": result["inputs"],
        "proposed": result["layers"]["proposed"],
        "analysed": {"kpi_index_planned_start": analysed["kpi_index_planned_start"],
                     "kpi_index_best_start": analysed["kpi_index_best_start"],
                     "per_model": analysed["per_model"],
                     "models_agree_on_direction": analysed["models_agree_on_direction"],
                     "ensemble_holdout": analysed["ensemble_holdout"],
                     "segments_vs_average_pct": {dim: {i["value"]: i["vs_average_pct"] for i in items}
                                                 for dim, items in analysed["segments"].items()}},
        "justified": result["layers"]["justified"],
    }
