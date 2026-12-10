"""Analysis to date, computed by code (doc/data/optimization_v1_pipeline.md section 5).

Budget and pacing for the campaign, each insertion order, each funnel stage and each line item; the line item KPI
against its brief target (to date and over the trailing days); the guardrails the files can evaluate; what works and
what does not; and a code signal for the verdict. The model reads these numbers and never recomputes them.

Pacing rule (brief): cumulative spend from flight start against even pacing = budget x days elapsed / flight days.
Performance rule (brief): KPI index = target/actual (lower is better) or actual/target (higher is better).
"""
from __future__ import annotations

import datetime as dt

from ..config import OptimizationConfig
from .kpis import kpi_index, kpi_key_for, kpi_values

CTV_TYPES = ("connected tv",)


def _r(v, n=2):
    return None if v is None else round(float(v), n)


def stage_for(io_name: str, objective: str, cfg: OptimizationConfig) -> str:
    """Funnel stage of an insertion order by name keywords; the campaign objective when no keyword hits."""
    text = f"_{(io_name or '').lower()}_"
    for stage, words in cfg.stage_keywords.items():
        if any(w in text for w in words):
            return stage
    obj = (objective or "").lower()
    if obj in ("consideration",):
        return "consideration"
    if obj in ("conversion", "leadgen", "appinstalls", "lead gen", "app installs"):
        return "conversion"
    return "awareness"


def pace_status(pct: float | None, settings) -> str:
    if pct is None:
        return "not_evaluated"
    if pct < settings.pacing_band_low_pct:
        return "under"
    if pct > settings.pacing_band_high_pct:
        return "over"
    return "on_track"


def _pacing_block(budget: float, spend: float, elapsed: int, flight_days: int, settings) -> dict:
    expected = budget * elapsed / flight_days if flight_days else 0.0
    pct = spend / expected * 100 if expected else None
    return {"budget": _r(budget), "spend_to_date": _r(spend), "expected_spend_to_date": _r(expected),
            "pacing_pct": _r(pct, 1), "pace_status": pace_status(pct, settings),
            "remaining_budget": _r(max(budget - spend, 0.0)), "share_spent_pct": _r(spend / budget * 100 if budget else None, 1)}


def _parse_date(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


def analyse_to_date(brief: dict, li_pivot: list[dict], daily: list[dict], daily_li: list[dict], sdf_lines: dict,
                    defs: dict, cfg: OptimizationConfig, settings) -> dict:
    warnings: list[str] = []
    dates = sorted(_parse_date(d["date"]) for d in daily)
    data_start, data_end = (dates[0], dates[-1]) if dates else (brief["flight_start"], brief["flight_start"])
    as_of = data_end
    if brief.get("as_of_date") and brief["as_of_date"] != data_end:
        warnings.append(f"brief as-of date {brief['as_of_date']} differs from the last data date {data_end}; "
                        f"the data date is used")
    flight_days = int(brief["flight_days"])
    elapsed = max(min((as_of - brief["flight_start"]).days + 1, flight_days), 0)
    remaining_days = max(flight_days - elapsed, 0)
    good = brief.get("good_index_threshold") or settings.kpi_good_index
    trailing_dates = {d.isoformat() for d in dates[-cfg.trailing_days:]}

    by_li = {r["line_item_id"]: r for r in li_pivot}
    sums_li: dict[str, dict] = {}
    for row in daily_li:
        if row["date"] in trailing_dates:
            acc = sums_li.setdefault(row["line_item_id"], {})
            for k, v in (row.get("sums") or {}).items():
                acc[k] = acc.get(k, 0.0) + v
    trailing_li = {li_id: kpi_values(acc, defs["kpis"]) for li_id, acc in sums_li.items()}

    def recompute(acc: dict, key: str) -> float | None:
        return acc.get(key)

    viewability_rule = next((g for g in brief.get("guardrails", []) if "viewab" in g["metric"].lower()), None)
    ios_out, lines_out = [], []
    for io in brief["ios"]:
        stage = stage_for(io["name"], brief["objective"], cfg)
        io_lines = [li for li in brief["line_items"] if li["io_id"] == io["io_id"]]
        io_spend = 0.0
        for li in io_lines:
            obs = by_li.get(li["line_item_id"], {})
            spend = float(obs.get("spend") or 0.0)
            io_spend += spend
            key = kpi_key_for(li["kpi_name"], defs)
            actual = obs.get(key) if key else None
            t_acc = trailing_li.get(li["line_item_id"], {})
            trailing = recompute(t_acc, key) if key and t_acc else None
            idx, t_idx = kpi_index(actual, li["kpi_target"], li["kpi_direction"]), \
                kpi_index(trailing, li["kpi_target"], li["kpi_direction"])
            kpi_status = "not_evaluated" if idx is None else ("good" if idx >= good else "low")
            if key is None:
                warnings.append(f"KPI '{li['kpi_name']}' of {li['name']} is not in the pivot KPI list; not evaluated")
            elif actual is None:
                warnings.append(f"{li['name']}: the files do not support {li['kpi_name']} (missing columns or zero base)")
            pacing = _pacing_block(li["budget"], spend, elapsed, flight_days, settings)
            trailing_spend = t_acc.get("spend", 0.0)
            guard = None
            if viewability_rule and li["type"].lower() not in CTV_TYPES and obs.get("viewability") is not None:
                guard = {"metric": viewability_rule["metric"], "threshold": viewability_rule["threshold"],
                         "observed": _r(obs["viewability"], 4),
                         "status": "pass" if obs["viewability"] >= viewability_rule["threshold"] else "fail"}
            lines_out.append({
                "line_item_id": li["line_item_id"], "name": li["name"], "io_id": io["io_id"], "io_name": io["name"],
                "stage": stage, "type": li["type"], "channel": li["channel"], **pacing,
                "avg_daily_spend": _r(spend / elapsed if elapsed else None),
                "trailing_avg_daily_spend": _r(trailing_spend / len(trailing_dates) if trailing_dates else None),
                "kpi": {"name": li["kpi_name"], "key": key, "target": li["kpi_target"], "direction": li["kpi_direction"],
                        "actual_to_date": _r(actual, 6), "actual_trailing": _r(trailing, 6),
                        "index_to_date": idx, "index_trailing": t_idx, "status": kpi_status},
                "delivery": {k: obs.get(k) for k in ("impressions", "clicks", "conversions", "ctr", "cpm", "viewability",
                                                     "vcr", "cpcv", "vcpm", "cpa") if obs.get(k) is not None},
                "viewability_guardrail": guard,
                "frequency_cap_per_week": li.get("frequency_cap_per_week"),
                "settings": sdf_lines.get(li["line_item_id"], {}),
                "source": li.get("source"),
            })
        block = _pacing_block(io["budget"], io_spend, elapsed, flight_days, settings)
        ios_out.append({"io_id": io["io_id"], "name": io["name"], "stage": stage, "pacing": io.get("pacing"),
                        "line_item_ids": [li["line_item_id"] for li in io_lines], **block})

    total = float(brief["total_budget"])
    spend = sum(float(l["spend_to_date"] or 0) for l in lines_out)
    campaign = _pacing_block(total, spend, elapsed, flight_days, settings)
    trailing_spend = sum(d.get("spend") or 0 for d in daily if d["date"] in trailing_dates)
    trailing_avg = trailing_spend / len(trailing_dates) if trailing_dates else 0.0
    campaign.update({
        "avg_daily_spend": _r(spend / elapsed if elapsed else None),
        "trailing_avg_daily_spend": _r(trailing_avg),
        "required_daily_spend": _r(campaign["remaining_budget"] / remaining_days if remaining_days else None),
        "projected_end_spend_at_trailing_rate": _r(spend + trailing_avg * remaining_days),
        "projected_end_pct_of_budget": _r((spend + trailing_avg * remaining_days) / total * 100 if total else None, 1),
    })
    stages = []
    for stage in dict.fromkeys(io["stage"] for io in ios_out):
        members = [io for io in ios_out if io["stage"] == stage]
        budget = sum(io["budget"] for io in members)
        st_spend = sum(io["spend_to_date"] for io in members)
        stages.append({"stage": stage, "io_ids": [io["io_id"] for io in members],
                       "share_of_budget_pct": _r(budget / total * 100 if total else None, 1),
                       "share_of_spend_pct": _r(st_spend / spend * 100 if spend else None, 1),
                       **_pacing_block(budget, st_spend, elapsed, flight_days, settings)})

    guardrails = []
    for g in brief.get("guardrails", []):
        if "viewab" in g["metric"].lower():
            checks = [l["viewability_guardrail"] for l in lines_out if l["viewability_guardrail"]]
            failing = [l["name"] for l in lines_out if (l["viewability_guardrail"] or {}).get("status") == "fail"]
            guardrails.append({"metric": g["metric"], "operator": g["operator"], "threshold": g["threshold"],
                               "applies_to": g["applies_to"],
                               "status": "fail" if failing else ("pass" if checks else "not_evaluated"),
                               "failing_line_items": failing, "source": g.get("source")})
        else:
            guardrails.append({"metric": g["metric"], "operator": g["operator"], "threshold": g["threshold"],
                               "applies_to": g["applies_to"], "status": "not_evaluated", "failing_line_items": [],
                               "note": "not in the v1 input files (creative, device, geography)",
                               "source": g.get("source")})

    working, not_working = [], []
    severe = False
    for l in lines_out:
        k = l["kpi"]
        facts = (f"{l['name']}: {k['name']} {k['actual_to_date']} vs target {k['target']} (index {k['index_to_date']}), "
                 f"pacing {l['pacing_pct']}%")
        problems = []
        if k["status"] == "low":
            problems.append("KPI below target")
            severe = severe or (k["index_to_date"] or 1) < cfg.severe_kpi_index
        if l["pace_status"] != "on_track" and l["pacing_pct"] is not None:
            problems.append(f"pacing {l['pace_status']}")
            band_gap = max(settings.pacing_band_low_pct - l["pacing_pct"], l["pacing_pct"] - settings.pacing_band_high_pct)
            severe = severe or band_gap > cfg.severe_pacing_points
        if (l["viewability_guardrail"] or {}).get("status") == "fail":
            problems.append(f"viewability {l['viewability_guardrail']['observed']:.1%} below "
                            f"{l['viewability_guardrail']['threshold']:.0%}")
            severe = True
        if problems:
            not_working.append({"line_item_id": l["line_item_id"], "fact": facts, "issues": problems})
        elif k["status"] == "good":
            working.append({"line_item_id": l["line_item_id"], "fact": facts, "issues": []})
        if k["index_trailing"] is not None and k["index_to_date"] is not None \
                and k["index_trailing"] < k["index_to_date"] - 0.05 and not problems:
            not_working.append({"line_item_id": l["line_item_id"], "fact": f"{l['name']}: {k['name']} trailing "
                                f"{cfg.trailing_days}-day index {k['index_trailing']} is weaker than to date "
                                f"{k['index_to_date']}", "issues": ["KPI trend weakening"]})
    if severe:
        signal = "very_necessary"
    elif not_working or campaign["pace_status"] != "on_track":
        signal = "can_optimize"
    else:
        signal = "no_need"

    return {
        "as_of": {"data_start": data_start.isoformat(), "data_end": data_end.isoformat(),
                  "brief_as_of_date": brief["as_of_date"].isoformat() if brief.get("as_of_date") else None,
                  "flight_start": brief["flight_start"].isoformat(), "flight_end": brief["flight_end"].isoformat(),
                  "flight_days": flight_days, "days_elapsed": elapsed, "days_remaining": remaining_days,
                  "checkpoint_pct": _r(elapsed / flight_days * 100 if flight_days else None, 1),
                  "trailing_days": sorted(trailing_dates)},
        "campaign": {**campaign, "currency": brief["currency"], "good_kpi_index": good,
                     "pacing_band_pct": [settings.pacing_band_low_pct, settings.pacing_band_high_pct]},
        "insertion_orders": ios_out,
        "stages": stages,
        "line_items": lines_out,
        "guardrails": guardrails,
        "working_well": working,
        "not_working": not_working,
        "code_signal": signal,
        "warnings": warnings,
    }
