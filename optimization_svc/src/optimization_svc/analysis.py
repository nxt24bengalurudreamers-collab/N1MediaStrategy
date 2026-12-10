"""Pacing, KPI index, quadrant and next-window envelope (doc/architecture/12 section 7.2; glossary section 3).

All arithmetic happens here, in code. The model reads the results; it does not compute them (decision D-008).
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

from platform_svc.common import ApiError
from platform_svc.settings import Settings

CTV_TYPES = ("connected tv",)
CONVERSION_KPIS = ("cpa",)


def kpi_actual(name: str, items: list[dict]) -> float | None:
    key = (name or "").strip().lower()
    cost = sum(r["cost"] for r in items)
    conv = sum(r["conversions"] for r in items)
    starts = sum(r["starts"] for r in items)
    completes = sum(r["completes"] for r in items)
    viewable = sum(r["viewable"] for r in items)
    if key == "cpa":
        return cost / conv if conv else None
    if key == "cpcv":
        return cost / completes if completes else None
    if key == "cpv":
        return cost / starts if starts else None
    if key == "vcpm":
        return cost / viewable * 1000 if viewable else None
    if key in ("video completion rate", "vcr", "completion rate"):
        return completes / starts if starts else None
    return None


def kpi_index(actual: float | None, target: float | None, direction: str) -> float | None:
    if actual is None or target is None or actual == 0 or target == 0:
        return None
    return round(target / actual, 4) if direction == "lower_is_better" else round(actual / target, 4)


def _r(value, places: int = 2):
    return None if value is None else round(value, places)


def analyse(rows: list[dict], brief: dict, window_days: int, horizon_days: int, settings: Settings,
            daily_filename: str, footer_rows: int) -> dict:
    dates = sorted({r["date"] for r in rows})
    if window_days < 1 or horizon_days < 1:
        raise ApiError(422, "VALIDATION_FAILED", "window_days and horizon_days must be at least 1")
    window_dates = dates[-window_days:]
    window_set = set(window_dates)
    window_rows = [r for r in rows if r["date"] in window_set]
    analysis_days = len(window_dates)
    as_of = dates[-1]
    flight_start, flight_end, flight_days = brief["flight_start"], brief["flight_end"], brief["flight_days"]
    elapsed = brief.get("flight_days_elapsed") or max(1, min(flight_days, (as_of - flight_start).days + 1))
    horizon_start = as_of + dt.timedelta(days=1)
    horizon_end = min(horizon_start + dt.timedelta(days=horizon_days - 1), flight_end)
    horizon_effective = max(1, (horizon_end - horizon_start).days + 1)
    step = settings.max_step_size_pct / 100.0
    low_band, high_band = settings.pacing_band_low_pct, settings.pacing_band_high_pct
    good = settings.kpi_good_index
    warnings: list[str] = []

    brief_lines = {li["line_item_id"]: li for li in brief["line_items"]}
    total_budget = brief["total_budget"]
    by_line: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_line[r["li_id"]].append(r)
    last3 = set(window_dates[-3:])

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
        {"id": "O-07", "label": "Analysis window start", "value": window_dates[0].isoformat(), "unit": "date",
         "source": f"{daily_filename}: Date column"},
        {"id": "O-08", "label": "Analysis window end", "value": window_dates[-1].isoformat(), "unit": "date",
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
        ltype = items[0]["li_type"]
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
        o_budget = new_obs(f"Line budget {li_id} (reference brief)", budget, brief["currency"],
                           brief_li["source"])
        o_target = new_obs(f"KPI target {li_id} ({brief_li['kpi_name']}, {brief_li['kpi_direction'].replace('_', ' ')})",
                           brief_li["kpi_target"], brief_li["kpi_name"], brief_li["source"])
        expected = budget * elapsed / flight_days
        pacing = round(cum_revenue / expected * 100, 2) if expected else None
        if pacing is None:
            pace_status = "not_evaluated"
        elif pacing < low_band:
            pace_status = "under"
        elif pacing > high_band:
            pace_status = "over"
        else:
            pace_status = "on_track"
        actual = kpi_actual(brief_li["kpi_name"], [r for r in items if r["date"] in last3])
        index = kpi_index(actual, brief_li["kpi_target"], brief_li["kpi_direction"])
        kpi_status = "not_evaluated" if index is None else ("good" if index >= good else "low")
        tracking_break = (brief_li["kpi_name"].lower() in CONVERSION_KPIS
                          and clicks_w >= settings.tracking_break_min_clicks and conv_w == 0)
        if tracking_break:
            quadrant = "not_classified"
        elif pace_status == "not_evaluated" or kpi_status == "not_evaluated":
            quadrant = "not_classified"
        else:
            pace_ok = pace_status == "on_track"
            is_good = kpi_status == "good"
            quadrant = ("Q1" if is_good else "Q2") if pace_ok else ("Q3" if is_good else "Q4")

        remaining = max(0.0, round(budget - cum_revenue, 2))
        days_left = max(1, flight_days - elapsed)
        run_rate = sum(r["revenue"] for r in window_items) / analysis_days
        prior_horizon = round(run_rate * horizon_effective, 2)
        needed = round(remaining / days_left * horizon_effective, 2)
        env_low, env_high = round(prior_horizon * (1 - step), 2), round(prior_horizon * (1 + step), 2)
        envelope_target = min(max(needed, env_low), env_high, remaining)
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
    counts = {q: sum(1 for d in diagnosis if d["quadrant"] == q) for q in ("Q1", "Q2", "Q3", "Q4", "not_classified")}
    calculations.append({"id": "A-00", "label": "Quadrant counts for the window",
                         "formula": "count of lines per quadrant", "value": ", ".join(f"{k} {v}" for k, v in counts.items()),
                         "inputs": ["O-07", "O-08"]})
    campaign_remaining = max(0.0, round(total_budget - total_cum_revenue, 2))
    calculations.append({"id": "A-99", "label": "Campaign budget remaining (total minus cumulative revenue)",
                         "formula": "total budget - sum of cumulative revenue", "value": round(campaign_remaining, 2),
                         "inputs": ["O-01"]})

    # Guardrail: viewability across non-CTV lines in the window.
    viewable = sum(r["viewable"] for r in window_rows if not any(t in r["li_type"].lower() for t in CTV_TYPES))
    measurable = sum(r["measurable"] for r in window_rows if not any(t in r["li_type"].lower() for t in CTV_TYPES))
    viewability = round(viewable / measurable, 4) if measurable else None
    guardrails = []
    for g in brief["guardrails"]:
        metric = g["metric"].lower()
        if "viewab" in metric and viewability is not None:
            ok = viewability >= g["threshold"] if g["operator"] == ">=" else viewability <= g["threshold"]
            status = "pass" if ok else "fail"
            observed_value = viewability
        else:
            status, observed_value = "not_evaluated", None
        guardrails.append({"guardrail_id": f"G-{len(guardrails) + 1:02d}", "metric": g["metric"],
                           "operator": g["operator"], "threshold": g["threshold"], "applies_to": g["applies_to"],
                           "source": "brief", "status": status, "observed_value": observed_value})
    calculations.append({"id": "A-98", "label": "Viewability in window, non-CTV lines (measured)",
                         "formula": "sum viewable impressions / sum measurable impressions",
                         "value": viewability, "inputs": ["O-07", "O-08"]})
    if any(g["status"] == "not_evaluated" for g in guardrails):
        warnings.append("IVT and brand-safety guardrails need file 11 (verification), which is not in V1 input")

    return {
        "window": {"analysis_start": window_dates[0].isoformat(), "analysis_end": window_dates[-1].isoformat(),
                   "analysis_days": analysis_days, "horizon_start": horizon_start.isoformat(),
                   "horizon_end": horizon_end.isoformat(), "horizon_days": horizon_effective,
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
