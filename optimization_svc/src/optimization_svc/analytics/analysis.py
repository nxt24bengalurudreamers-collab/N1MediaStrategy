"""Pacing, KPI index, quadrant, tracking break, horizon envelope and viewability guardrail (glossary section 3).

All arithmetic happens here, in code. The model reads the results; it does not compute them (decision D-008).
KPI definitions (names, aliases, formula text, direction default, source columns) come from
config/kpi_definitions.json. The path is read from KPI_DEFINITIONS_FILE (see config/README.md).
"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from platform_svc.common.helpers import ApiError
from platform_svc.common.settings import PROJECT_ROOT, Settings

from ..models.constants import CTV_LINE_TYPES, QUADRANTS
from ..models.window import plan_horizon, select_window

DEFAULT_KPI_DEFINITIONS = "optimization_svc/config/kpi_definitions.json"
SOURCE_COLUMNS = ("cost", "conversions", "starts", "completes", "viewable")


@dataclass(frozen=True)
class KpiDefinition:
    key: str
    aliases: tuple[str, ...]
    formula: str
    direction_default: str
    numerator: str
    denominator: str
    scale: float
    source_columns: tuple[str, ...]
    tracking_break_applies: bool


def kpi_definitions_path() -> Path:
    raw = os.environ.get("KPI_DEFINITIONS_FILE") or DEFAULT_KPI_DEFINITIONS
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path


@lru_cache(maxsize=4)
def _load_kpis(path_text: str) -> tuple[KpiDefinition, ...]:
    data = json.loads(Path(path_text).read_text(encoding="utf-8"))
    definitions = []
    for entry in data["kpis"]:
        key = entry["key"].strip().lower()
        columns = tuple(entry["source_columns"])
        for column in (entry["numerator"], entry["denominator"], *columns):
            if column not in SOURCE_COLUMNS:
                raise ValueError(f"KPI '{key}' uses '{column}', which is not a known source column")
        if entry["numerator"] not in columns or entry["denominator"] not in columns:
            raise ValueError(f"KPI '{key}': numerator and denominator must be listed in source_columns")
        definitions.append(KpiDefinition(
            key=key,
            aliases=tuple(alias.strip().lower() for alias in entry.get("aliases", [])),
            formula=entry["formula"],
            direction_default=entry["direction_default"],
            numerator=entry["numerator"],
            denominator=entry["denominator"],
            scale=float(entry.get("scale", 1)),
            source_columns=columns,
            tracking_break_applies=bool(entry.get("tracking_break_applies", False)),
        ))
    return tuple(definitions)


def load_kpi_definitions() -> tuple[KpiDefinition, ...]:
    return _load_kpis(kpi_definitions_path().as_posix())


def find_kpi(name: str | None) -> KpiDefinition | None:
    """The KPI whose key or alias matches the brief's KPI name (case and surrounding spaces ignored)."""
    key = (name or "").strip().lower()
    if not key:
        return None
    for kpi in load_kpi_definitions():
        if key == kpi.key or key in kpi.aliases:
            return kpi
    return None


def kpi_actual(name: str, items: list[dict]) -> float | None:
    """Actual KPI value over the rows given: sum of the numerator column over sum of the denominator, times scale."""
    kpi = find_kpi(name)
    if kpi is None:
        return None
    numerator = sum(r[kpi.numerator] for r in items)
    denominator = sum(r[kpi.denominator] for r in items)
    if not denominator:
        return None
    return numerator / denominator * kpi.scale


def kpi_index(actual: float | None, target: float | None, direction: str | None) -> float | None:
    if actual is None or target is None or actual == 0 or target == 0:
        return None
    return round(target / actual, 4) if direction == "lower_is_better" else round(actual / target, 4)


def pacing_status(pacing: float | None, low_band: float, high_band: float) -> str:
    if pacing is None:
        return "not_evaluated"
    if pacing < low_band:
        return "under"
    if pacing > high_band:
        return "over"
    return "on_track"


def classify_quadrant(pace_status: str, kpi_status: str, tracking_break: bool) -> str:
    """Q1 on track and good, Q2 on track and low, Q3 behind and good, Q4 behind and low (glossary section 4)."""
    if tracking_break or pace_status == "not_evaluated" or kpi_status == "not_evaluated":
        return "not_classified"
    is_good = kpi_status == "good"
    if pace_status == "on_track":
        return "Q1" if is_good else "Q2"
    return "Q3" if is_good else "Q4"


def horizon_envelope(prior_horizon: float, needed: float, remaining: float, step: float) -> tuple[float, float, float]:
    """Low and high bounds (prior run rate plus or minus the step size) and the target clipped to both and to the
    remaining budget. Returns (low, high, target)."""
    env_low = round(prior_horizon * (1 - step), 2)
    env_high = round(prior_horizon * (1 + step), 2)
    target = min(max(needed, env_low), env_high, remaining)
    return env_low, env_high, target


def viewability(rows: list[dict]) -> float | None:
    """Viewable over measurable impressions, excluding connected TV lines. None when nothing is measurable."""
    eligible = [r for r in rows if not any(t in r["li_type"].lower() for t in CTV_LINE_TYPES)]
    measurable = sum(r["measurable"] for r in eligible)
    if not measurable:
        return None
    return round(sum(r["viewable"] for r in eligible) / measurable, 4)


def evaluate_guardrails(brief_guardrails: list[dict], observed_viewability: float | None) -> list[dict]:
    """Viewability is checked against the brief. IVT and brand safety need file 11, so they stay not_evaluated."""
    guardrails = []
    for g in brief_guardrails:
        metric = g["metric"].lower()
        if "viewab" in metric and observed_viewability is not None:
            if g["operator"] == ">=":
                ok = observed_viewability >= g["threshold"]
            else:
                ok = observed_viewability <= g["threshold"]
            status, observed_value = ("pass" if ok else "fail"), observed_viewability
        else:
            status, observed_value = "not_evaluated", None
        guardrails.append({"guardrail_id": f"G-{len(guardrails) + 1:02d}", "metric": g["metric"],
                           "operator": g["operator"], "threshold": g["threshold"], "applies_to": g["applies_to"],
                           "source": "brief", "status": status, "observed_value": observed_value})
    return guardrails


def _r(value, places: int = 2):
    return None if value is None else round(value, places)


def analyse(rows: list[dict], brief: dict, window_days: int, horizon_days: int, settings: Settings,
            daily_filename: str, footer_rows: int) -> dict:
    dates = sorted({r["date"] for r in rows})
    if window_days < 1 or horizon_days < 1:
        raise ApiError(422, "VALIDATION_FAILED", "window_days and horizon_days must be at least 1")
    window = select_window(dates, window_days)
    window_set = set(window.dates)
    window_rows = [r for r in rows if r["date"] in window_set]
    as_of = dates[-1]
    flight_start, flight_end, flight_days = brief["flight_start"], brief["flight_end"], brief["flight_days"]
    elapsed = brief.get("flight_days_elapsed") or max(1, min(flight_days, (as_of - flight_start).days + 1))
    horizon = plan_horizon(as_of, horizon_days, flight_end)
    step = settings.max_step_size_pct / 100.0
    low_band, high_band = settings.pacing_band_low_pct, settings.pacing_band_high_pct
    good = settings.kpi_good_index
    warnings: list[str] = []

    brief_lines = {li["line_item_id"]: li for li in brief["line_items"]}
    total_budget = brief["total_budget"]
    by_line: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_line[r["li_id"]].append(r)
    last3 = set(window.last(3))

    observed: list[dict] = [
        {"id": "O-01", "label": "Total budget", "value": total_budget, "unit": brief["currency"],
         "source": brief["sources"]["total_budget"]},
        {"id": "O-02", "label": "Flight start", "value": flight_start.isoformat(), "unit": "date",
         "source": brief["sources"]["flight_start"]},
        {"id": "O-03", "label": "Flight end", "value": flight_end.isoformat(), "unit": "date",
         "source": brief["sources"]["flight_end"]},
        {"id": "O-04", "label": "Flight days", "value": flight_days, "unit": "days",
         "source": brief["sources"]["flight_days"]},
        {"id": "O-05", "label": "Flight days elapsed at as-of date", "value": elapsed, "unit": "days",
         "source": "IO Summary (stated) or computed from the file's last date"},
        {"id": "O-06", "label": "Last date in the daily file (as-of)", "value": as_of.isoformat(), "unit": "date",
         "source": f"{daily_filename}: Date column"},
        {"id": "O-07", "label": "Analysis window start", "value": window.start.isoformat(), "unit": "date",
         "source": f"{daily_filename}: Date column"},
        {"id": "O-08", "label": "Analysis window end", "value": window.end.isoformat(), "unit": "date",
         "source": f"{daily_filename}: Date column"},
        {"id": "O-09", "label": "Rows read from the daily file", "value": len(rows), "unit": "rows",
         "source": f"{daily_filename}: data rows (footer skipped: {footer_rows})"},
    ]
    calculations: list[dict] = []
    diagnosis: list[dict] = []
    envelopes: dict[str, dict] = {}
    counter = 10

    def new_obs(label: str, value, unit: str, source: str) -> str:
        nonlocal counter
        ident = f"O-{counter:02d}"
        counter += 1
        observed.append({"id": ident, "label": label, "value": value, "unit": unit, "source": source})
        return ident

    total_cum_revenue = 0.0
    for li_id, items in sorted(by_line.items()):
        name = items[0]["li_name"]
        brief_li = brief_lines.get(li_id)
        cum_revenue = sum(r["revenue"] for r in items)
        total_cum_revenue += cum_revenue
        window_items = [r for r in items if r["date"] in window_set]
        spend_w = sum(r["cost"] for r in window_items)
        conv_w = sum(r["conversions"] for r in window_items)
        clicks_w = sum(r["clicks"] for r in window_items)
        o_cum = new_obs(f"Cumulative revenue {li_id} ({name})", _r(cum_revenue), brief["currency"],
                        f"{daily_filename}: rows for {li_id}")
        o_spend = new_obs(f"Window spend {li_id}", _r(spend_w), brief["currency"], f"{daily_filename}: window rows")
        o_conv = new_obs(f"Window conversions {li_id}", _r(conv_w, 0), "conversions", f"{daily_filename}: window rows")

        if brief_li is None:
            warnings.append(f"line {li_id} is not in the reference brief; pacing and KPI not evaluated")
            diagnosis.append({"line_item_id": li_id, "name": name, "pacing_pct": None, "pace_status": "not_evaluated",
                              "kpi_index": None, "kpi_status": "not_evaluated", "quadrant": "not_classified",
                              "spend": _r(spend_w), "conversions": _r(conv_w, 0), "tracking_break": False})
            continue

        budget = brief_li["budget"]
        kpi_def = find_kpi(brief_li["kpi_name"])
        direction = brief_li.get("kpi_direction") or (kpi_def.direction_default if kpi_def else None)
        o_budget = new_obs(f"Line budget {li_id} (reference brief)", budget, brief["currency"],
                           brief_li["source"])
        o_target = new_obs(f"KPI target {li_id} ({brief_li['kpi_name']}, "
                           f"{(direction or 'direction not stated').replace('_', ' ')})",
                           brief_li["kpi_target"], brief_li["kpi_name"], brief_li["source"])
        expected = budget * elapsed / flight_days
        pacing = round(cum_revenue / expected * 100, 2) if expected else None
        pace_status = pacing_status(pacing, low_band, high_band)
        actual = kpi_actual(brief_li["kpi_name"], [r for r in items if r["date"] in last3])
        index = kpi_index(actual, brief_li["kpi_target"], direction)
        kpi_status = "not_evaluated" if index is None else ("good" if index >= good else "low")
        tracking_break = bool(kpi_def and kpi_def.tracking_break_applies
                              and clicks_w >= settings.tracking_break_min_clicks and conv_w == 0)
        quadrant = classify_quadrant(pace_status, kpi_status, tracking_break)

        remaining = max(0.0, round(budget - cum_revenue, 2))
        days_left = max(1, flight_days - elapsed)
        run_rate = sum(r["revenue"] for r in window_items) / window.days
        prior_horizon = round(run_rate * horizon.days, 2)
        needed = round(remaining / days_left * horizon.days, 2)
        env_low, env_high, envelope_target = horizon_envelope(prior_horizon, needed, remaining, step)
        envelopes[li_id] = {"from": prior_horizon, "low": env_low, "high": env_high,
                            "target": round(envelope_target, 2), "remaining": remaining, "budget": budget,
                            "needed": needed}

        diagnosis.append({"line_item_id": li_id, "name": name, "pacing_pct": pacing, "pace_status": pace_status,
                          "kpi_index": index, "kpi_status": kpi_status, "quadrant": quadrant,
                          "spend": _r(spend_w), "conversions": _r(conv_w, 0), "tracking_break": tracking_break})
        k = len(diagnosis)
        calc_inputs = [o_cum, o_budget]
        calculations.append({"id": f"A-{k:02d}a", "label": f"Pacing % {li_id} ({name})",
                             "formula": "cumulative revenue / (line budget x elapsed days / flight days) x 100",
                             "value": pacing, "inputs": calc_inputs + ["O-04", "O-05"]})
        calculations.append({"id": f"A-{k:02d}b", "label": f"KPI index {li_id} over the last 3 days",
                             "formula": "target / actual (lower is better) or actual / target (higher is better)",
                             "value": index, "inputs": [o_target]})
        calculations.append({"id": f"A-{k:02d}c", "label": f"Horizon envelope {li_id}",
                             "formula": "prior run rate x horizon days; target = remaining / days left x horizon; "
                                        "clipped to +/- step size and to remaining budget",
                             "value": round(envelope_target, 2), "inputs": [o_cum, o_budget]})
        calculations.append({"id": f"A-{k:02d}d", "label": f"Spend and conversions in window {li_id}",
                             "formula": "sum over window rows", "value": _r(spend_w),
                             "inputs": [o_spend, o_conv]})
    counts = {q: sum(1 for d in diagnosis if d["quadrant"] == q) for q in QUADRANTS}
    calculations.append({"id": "A-00", "label": "Quadrant counts for the window",
                         "formula": "count of lines per quadrant", "value": ", ".join(f"{k} {v}" for k, v in counts.items()),
                         "inputs": ["O-07", "O-08"]})
    campaign_remaining = max(0.0, round(total_budget - total_cum_revenue, 2))
    calculations.append({"id": "A-99", "label": "Campaign budget remaining (total minus cumulative revenue)",
                         "formula": "total budget - sum of cumulative revenue", "value": round(campaign_remaining, 2),
                         "inputs": ["O-01"]})

    observed_viewability = viewability(window_rows)
    guardrails = evaluate_guardrails(brief["guardrails"], observed_viewability)
    calculations.append({"id": "A-98", "label": "Viewability in window, non-CTV lines (measured)",
                         "formula": "sum viewable impressions / sum measurable impressions",
                         "value": observed_viewability, "inputs": ["O-07", "O-08"]})
    if any(g["status"] == "not_evaluated" for g in guardrails):
        warnings.append("IVT and brand-safety guardrails need file 11 (verification), which is not in V1 input")

    return {
        "window": {"analysis_start": window.start.isoformat(), "analysis_end": window.end.isoformat(),
                   "analysis_days": window.days, "horizon_start": horizon.start.isoformat(),
                   "horizon_end": horizon.end.isoformat(), "horizon_days": horizon.days,
                   "elapsed_days": elapsed, "as_of": as_of.isoformat()},
        "observed": observed,
        "analysed": calculations,
        "diagnosis": diagnosis,
        "envelopes": envelopes,
        "guardrails": guardrails,
        "counts": counts,
        "campaign_remaining": round(campaign_remaining, 2),
        "warnings": warnings,
        "window_row_count": len(window_rows),
    }
