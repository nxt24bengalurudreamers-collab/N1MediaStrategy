"""Affiliate Marketing Dashboard (value-addition sub-service, standalone).

Pipeline: load network export + partner terms -> validate and PII guard -> aggregate per partner
-> KPIs -> rule flags -> tiering -> proposed actions with a separate projected layer
-> four-layer insights JSON, partner CSV, daily CSV and an HTML dashboard.

Rule-based and deterministic: no LLM call, no network call, no database. Standard library only, so it
cannot affect the stable services. Settings come from CLI flags or environment variables:
    AFFILIATE_RULES_PATH   thresholds JSON         (default: ../config/affiliate_rules.json)
    AFFILIATE_REPORT_PATH  network export CSV      (default: ../sample_data/affiliate_network_report.csv)
    AFFILIATE_TERMS_PATH   partner terms CSV       (default: ../sample_data/partner_terms.csv)
    AFFILIATE_OUTPUT_DIR   where outputs go        (default: ../output)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import statistics
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NUMERIC = ["clicks", "orders", "gross_revenue_inr", "reversed_orders", "reversed_revenue_inr",
           "approved_revenue_inr", "commission_inr", "new_customer_orders"]
RISK_FLAGS = {"HIGH_REVERSAL", "CR_OUTLIER", "CLICK_SPIKE", "COMMISSION_OVER_CONTRACT"}
TIER_COLOR = {"Scale": "#2e7d32", "Maintain": "#2f5597", "Optimise": "#c98a00", "Review": "#8e44ad", "Pause": "#b3261e"}
TYPE_COLOR = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#9aa3af"]


# ---------------------------------------------------------------- formatting
def inr(value: float, decimals: int = 0) -> str:
    """Indian digit grouping: 1,00,000."""
    neg = value < 0
    value = abs(round(value, decimals))
    whole, _, frac = f"{value:.{decimals}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{'-' if neg else ''}₹{whole}{'.' + frac if frac else ''}"


def inr_short(value: float) -> str:
    if abs(value) >= 1e7:
        return f"₹{value / 1e7:.2f} Cr"
    if abs(value) >= 1e5:
        return f"₹{value / 1e5:.2f} L"
    return inr(value)


def pct(v: float | None, d: int = 1) -> str:
    return "—" if v is None else f"{v * 100:.{d}f}%"


def safe_div(a: float, b: float) -> float | None:
    return a / b if b else None


# ---------------------------------------------------------------- stage 1: load and validate
def load_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def validate(rows: list[dict], terms: dict, rules: dict) -> tuple[list[dict], dict]:
    """Type-cast, drop bad rows, drop PII-like columns. Returns clean rows and a data-quality report."""
    dq = {"rows_in": len(rows), "rows_dropped": [], "pii_columns_dropped": [], "unknown_partners": [], "missing_columns": []}
    if rows:
        cols = list(rows[0])
        dq["missing_columns"] = [c for c in rules["required_columns"] if c not in cols]
        if dq["missing_columns"]:
            raise SystemExit(f"Affiliate export is missing columns: {dq['missing_columns']}")
        pii = [c for c in cols if any(p in c.lower() for p in rules["pii_column_patterns"])]
        dq["pii_columns_dropped"] = pii
    clean = []
    for i, row in enumerate(rows, start=2):
        for c in dq["pii_columns_dropped"]:
            row.pop(c, None)
        try:
            row["date"] = date.fromisoformat(row["date"])
            for c in NUMERIC:
                row[c] = float(row.get(c) or 0)
        except ValueError as exc:
            dq["rows_dropped"].append({"line": i, "reason": f"bad value: {exc}"})
            continue
        if any(row[c] < 0 for c in NUMERIC):
            dq["rows_dropped"].append({"line": i, "reason": "negative value"})
            continue
        if row["orders"] > row["clicks"] > 0:
            dq["rows_dropped"].append({"line": i, "reason": "orders exceed clicks"})
            continue
        if row["partner_id"] not in terms and row["partner_id"] not in dq["unknown_partners"]:
            dq["unknown_partners"].append(row["partner_id"])
        clean.append(row)
    dq["rows_used"] = len(clean)
    return clean, dq


# ---------------------------------------------------------------- stage 2: aggregate and KPIs
def aggregate(rows: list[dict], terms: dict, rules: dict) -> tuple[list[dict], dict, list[date]]:
    by_partner: dict[str, dict] = {}
    daily: dict[str, dict[date, dict]] = defaultdict(dict)
    for r in rows:
        p = by_partner.setdefault(r["partner_id"], {"partner_id": r["partner_id"], "partner_name": r["partner_name"],
                                                     "partner_type": r["partner_type"], **{c: 0.0 for c in NUMERIC}})
        for c in NUMERIC:
            p[c] += r[c]
        daily[r["partner_id"]][r["date"]] = r
    dates = sorted({r["date"] for r in rows})
    incr = rules["projection"]["incrementality_by_type"]
    out = []
    for pid, p in by_partner.items():
        t = terms.get(pid, {})
        contract = float(t.get("contract_commission_rate") or 0)
        months = max(1, round(len(dates) / 30))
        fixed_fee = float(t.get("fixed_fee_inr") or 0) * months
        approved_orders = p["orders"] - p["reversed_orders"]
        total_cost = p["commission_inr"] + fixed_fee
        p.update({
            "approved_orders": approved_orders,
            "contract_commission_rate": contract,
            "fixed_fee_inr": fixed_fee,
            "total_cost_inr": total_cost,
            "conversion_rate": safe_div(p["orders"], p["clicks"]),
            "aov_inr": safe_div(p["approved_revenue_inr"], approved_orders),
            "epc_inr": safe_div(p["commission_inr"], p["clicks"]),
            "effective_commission_rate": safe_div(p["commission_inr"], p["approved_revenue_inr"]),
            "reversal_rate": safe_div(p["reversed_orders"], p["orders"]),
            "new_customer_share": safe_div(p["new_customer_orders"], approved_orders),
            "cpa_inr": safe_div(total_cost, approved_orders),
            "roas": safe_div(p["approved_revenue_inr"], total_cost),
            "roi": safe_div(p["approved_revenue_inr"] - total_cost, total_cost),
            "incrementality_assumption": incr.get(p["partner_type"], 0.5),
        })
        p["incremental_roas"] = (p["roas"] or 0) * p["incrementality_assumption"]
        # Last 7 days vs the 7 days before.
        last7 = [d for d in dates[-7:]]
        prev7 = [d for d in dates[-14:-7]]
        rev_last = sum(daily[pid][d]["approved_revenue_inr"] for d in last7 if d in daily[pid])
        rev_prev = sum(daily[pid][d]["approved_revenue_inr"] for d in prev7 if d in daily[pid])
        p["revenue_last7_inr"], p["revenue_prev7_inr"] = rev_last, rev_prev
        p["trend_7d"] = safe_div(rev_last - rev_prev, rev_prev)
        p["daily_clicks"] = [daily[pid].get(d, {}).get("clicks", 0) for d in dates]
        p["daily_revenue"] = [daily[pid].get(d, {}).get("approved_revenue_inr", 0) for d in dates]
        out.append(p)
    total_rev = sum(p["approved_revenue_inr"] for p in out) or 1
    for p in out:
        p["revenue_share"] = p["approved_revenue_inr"] / total_rev
    out.sort(key=lambda x: -x["approved_revenue_inr"])
    return out, daily, dates


# ---------------------------------------------------------------- stage 3: flags and tiers
def flag(partners: list[dict], daily: dict, dates: list[date], rules: dict) -> None:
    f = rules["flags"]
    median_cr = statistics.median(p["conversion_rate"] or 0 for p in partners)
    for p in partners:
        flags = []
        if (p["reversal_rate"] or 0) > f["high_reversal_rate"]:
            flags.append({"code": "HIGH_REVERSAL", "detail": f"{pct(p['reversal_rate'])} of orders reversed (limit {pct(f['high_reversal_rate'], 0)})"})
        if median_cr and (p["conversion_rate"] or 0) > f["conversion_rate_outlier_multiple"] * median_cr:
            flags.append({"code": "CR_OUTLIER", "detail": f"conversion {pct(p['conversion_rate'])} vs partner median {pct(median_cr)} "
                                                          f"({(p['conversion_rate'] / median_cr):.1f}x); check for cookie stuffing or forced clicks"})
        eff, contract = p["effective_commission_rate"] or 0, p["contract_commission_rate"]
        if contract and eff > contract + f["commission_over_contract_tolerance"]:
            over = p["commission_inr"] - p["approved_revenue_inr"] * contract
            p["commission_overpaid_inr"] = over
            flags.append({"code": "COMMISSION_OVER_CONTRACT", "detail": f"paid {pct(eff, 2)} vs contract {pct(contract, 2)}: {inr(over)} above contract"})
        clicks = p["daily_clicks"]
        med_clicks = statistics.median(clicks) if clicks else 0
        spike_days = []
        for d in dates:
            row = daily[p["partner_id"]].get(d)
            if not row or not med_clicks:
                continue
            day_cr = safe_div(row["orders"], row["clicks"]) or 0
            if row["clicks"] > f["click_spike_multiple"] * med_clicks and day_cr < f["click_spike_max_cr_ratio"] * (p["conversion_rate"] or 0):
                spike_days.append(d.isoformat())
        if spike_days:
            p["spike_days"] = spike_days
            flags.append({"code": "CLICK_SPIKE", "detail": f"clicks above {f['click_spike_multiple']:.0f}x the daily median with no matching orders on {', '.join(spike_days)}; possible bot traffic"})
        if p["trend_7d"] is not None and p["trend_7d"] < f["trend_decline_pct"]:
            flags.append({"code": "TREND_DECLINE", "detail": f"revenue last 7 days {pct(p['trend_7d'])} vs the 7 days before"})
        if p["partner_type"] in f["low_new_customer_types"] and (p["new_customer_share"] or 0) < f["low_new_customer_share"]:
            flags.append({"code": "LOW_NEW_CUSTOMERS", "detail": f"only {pct(p['new_customer_share'])} new customers; likely capturing sales that would happen anyway"})
        p["flags"] = flags


def tier(partners: list[dict], rules: dict) -> None:
    t = rules["tiers"]
    for p in partners:
        codes = {fl["code"] for fl in p["flags"]}
        risk = codes & RISK_FLAGS
        metric = p[t["tier_metric"]]
        if len(risk) >= 2 or metric < t["pause_below"]:
            p["tier"], why = "Pause", (f"{len(risk)} risk flags" if len(risk) >= 2 else f"est. incremental ROAS {metric:.1f} below {t['pause_below']}")
        elif risk:
            p["tier"], why = "Review", "risk flag: " + ", ".join(c.replace("_", " ").lower() for c in sorted(risk))
        elif metric >= t["scale_min"] and (p["new_customer_share"] or 0) >= t["scale_min_new_customer_share"] and not codes:
            p["tier"], why = "Scale", f"est. incremental ROAS {metric:.1f} and {pct(p['new_customer_share'], 0)} new customers"
        elif codes or metric < t["maintain_min"]:
            p["tier"], why = "Optimise", ", ".join(c.replace("_", " ").lower() for c in sorted(codes)) or f"est. incremental ROAS {metric:.1f} below {t['maintain_min']}"
        else:
            p["tier"], why = "Maintain", f"est. incremental ROAS {metric:.1f}, no flags"
        p["tier_reason"] = why


# ---------------------------------------------------------------- stage 4: proposals and projection
def propose(partners: list[dict], rules: dict) -> list[dict]:
    pr = rules["projection"]
    actions = []
    for p in partners:
        codes = {fl["code"] for fl in p["flags"]}
        base = {"partner_id": p["partner_id"], "partner_name": p["partner_name"], "tier": p["tier"]}
        if p["tier"] == "Pause":
            actions.append({**base, "action": "Pause the partner and hold pending payouts until traffic is validated",
                            "projected_cost_saved_inr": p["total_cost_inr"],
                            "projected_revenue_at_risk_inr": p["approved_revenue_inr"] * p["incrementality_assumption"]})
        if "COMMISSION_OVER_CONTRACT" in codes:
            actions.append({**base, "action": f"Recover commission paid above contract ({inr(p.get('commission_overpaid_inr', 0))}) and fix the network rate card",
                            "projected_cost_saved_inr": p.get("commission_overpaid_inr", 0), "projected_revenue_at_risk_inr": 0})
        if "CR_OUTLIER" in codes or "CLICK_SPIKE" in codes:
            days = ", ".join(p.get("spike_days", [])) or "the whole period"
            actions.append({**base, "action": f"Ask the network for a traffic-quality audit ({days}); withhold commission on suspect days",
                            "projected_cost_saved_inr": 0, "projected_revenue_at_risk_inr": 0})
        if p["tier"] == "Scale":
            uplift = pr["scale_budget_uplift"]
            add_cost = p["total_cost_inr"] * uplift
            add_rev = add_cost * (p["roas"] or 0) * pr["scale_diminishing_return"]
            actions.append({**base, "action": f"Raise commission budget by {pct(uplift, 0)} (priority placement or a higher creator tier)",
                            "projected_added_cost_inr": add_cost, "projected_added_revenue_inr": add_rev})
        if p["tier"] == "Pause":
            continue  # a paused partner gets no optimisation actions; its cost is already counted as saved
        if "LOW_NEW_CUSTOMERS" in codes:
            returning = 1 - (p["new_customer_share"] or 0)
            actions.append({**base, "action": "Move to a new-customer commission (full rate on new customers, reduced rate on returning)",
                            "projected_cost_saved_inr": p["commission_inr"] * returning * pr["new_customer_model_cost_shift"],
                            "projected_revenue_at_risk_inr": p["approved_revenue_inr"] * returning * p["incrementality_assumption"] * pr["new_customer_model_revenue_loss"]})
        if "TREND_DECLINE" in codes:
            actions.append({**base, "action": "Check placement and ranking with the partner; refresh offer and creatives",
                            "projected_cost_saved_inr": 0, "projected_revenue_at_risk_inr": 0})
    return actions


# ---------------------------------------------------------------- stage 5: four-layer insights
def build_insights(partners, dates, dq, actions, rules, paths, run_at) -> dict:
    tot = {c: sum(p[c] for p in partners) for c in ["clicks", "orders", "approved_orders", "approved_revenue_inr",
                                                   "commission_inr", "fixed_fee_inr", "total_cost_inr", "reversed_orders",
                                                   "new_customer_orders"]}
    by_type = defaultdict(float)
    for p in partners:
        by_type[p["partner_type"]] += p["approved_revenue_inr"]
    tiers = defaultdict(list)
    for p in partners:
        tiers[p["tier"]].append(p["partner_name"])
    top3 = sum(p["revenue_share"] for p in partners[:3])
    saved = sum(a.get("projected_cost_saved_inr", 0) for a in actions)
    at_risk = sum(a.get("projected_revenue_at_risk_inr", 0) for a in actions)
    add_cost = sum(a.get("projected_added_cost_inr", 0) for a in actions)
    add_rev = sum(a.get("projected_added_revenue_inr", 0) for a in actions)
    keep = ["partner_id", "partner_name", "partner_type", "tier", "clicks", "orders", "approved_orders",
            "approved_revenue_inr", "commission_inr", "total_cost_inr", "roas", "incremental_roas",
            "reversal_rate", "new_customer_share", "conversion_rate", "trend_7d"]
    return {
        "service": "affiliate_dashboard",
        "version": "v0.1-sample",
        "run_at_utc": run_at,
        "observed": {
            "report_file": paths["report"].name, "report_sha256": hashlib.sha256(paths["report"].read_bytes()).hexdigest(),
            "terms_file": paths["terms"].name, "rules_version": rules["rules_version"],
            "period": {"start": dates[0].isoformat(), "end": dates[-1].isoformat(), "days": len(dates)},
            "partners": len(partners), "data_quality": dq,
            "totals": tot,
        },
        "analysed": {
            "kpis": {
                "conversion_rate": safe_div(tot["orders"], tot["clicks"]),
                "reversal_rate": safe_div(tot["reversed_orders"], tot["orders"]),
                "aov_inr": safe_div(tot["approved_revenue_inr"], tot["approved_orders"]),
                "roas": safe_div(tot["approved_revenue_inr"], tot["total_cost_inr"]),
                "effective_commission_rate": safe_div(tot["commission_inr"], tot["approved_revenue_inr"]),
                "new_customer_share": safe_div(tot["new_customer_orders"], tot["approved_orders"]),
                "cpa_inr": safe_div(tot["total_cost_inr"], tot["approved_orders"]),
                "top3_revenue_share": top3,
            },
            "revenue_by_partner_type": dict(sorted(by_type.items(), key=lambda kv: -kv[1])),
            "tiers": dict(tiers),
            "flags": [{"partner_id": p["partner_id"], "partner_name": p["partner_name"], **fl} for p in partners for fl in p["flags"]],
            "partners": [{k: p[k] for k in keep} for p in partners],
        },
        "proposed": {"actions": actions,
                     "constraint": "No partner budget increases beyond the configured uplift; payout holds and rate changes go through the network, never automatically."},
        "projected": {
            "_label": "PROJECTED. Not observed. Based on the assumptions listed under justified.",
            "cost_saved_inr": saved, "revenue_at_risk_inr": at_risk,
            "added_cost_inr": add_cost, "added_revenue_inr": add_rev,
            "programme_cost_after_inr": tot["total_cost_inr"] - saved + add_cost,
            "programme_revenue_after_inr": tot["approved_revenue_inr"] - at_risk + add_rev,
            "roas_before": safe_div(tot["approved_revenue_inr"], tot["total_cost_inr"]),
            "roas_after": safe_div(tot["approved_revenue_inr"] - at_risk + add_rev, tot["total_cost_inr"] - saved + add_cost),
        },
        "justified": {
            "reasoning": [
                f"Last-click ROAS ranks coupon and cashback partners highly, but they show low new-customer shares; tiering uses estimated incremental ROAS so these partners are not over-rewarded.",
                f"Top three partners bring {pct(top3, 0)} of approved revenue, so their health drives the programme.",
                "Risk flags (reversals, conversion outliers, click spikes, over-contract commission) point to payout leakage rather than performance; they lead to review or pause before any scale decision.",
                "Partners that bring mostly new customers at a healthy incremental ROAS are the ones where extra commission most likely buys extra sales.",
            ],
            "assumptions": [f"ASSUMPTION: incrementality by partner type = {json.dumps(rules['projection']['incrementality_by_type'])}",
                            f"ASSUMPTION: scaled budget returns {rules['projection']['scale_diminishing_return']:.0%} of current ROAS (diminishing returns).",
                            f"ASSUMPTION: a new-customer commission model saves {rules['projection']['new_customer_model_cost_shift']:.0%} of the commission now paid on returning customers and loses {rules['projection']['new_customer_model_revenue_loss']:.0%} of their incremental revenue.",
                            "ASSUMPTION: fixed fees in partner_terms.csv are monthly."],
            "confidence": "high for observed totals and flags (direct arithmetic); medium for tiers (depend on incrementality assumptions); low-to-medium for projected numbers",
            "risks": ["Incrementality by type is a planning assumption, not a measured holdout result.",
                      "Pausing a partner mid-season can affect relationships and network standing; confirm with the account lead."],
            "what_would_change_the_answer": ["A holdout or geo test that measures real incrementality per partner.",
                                             "Network confirmation that flagged traffic is valid.",
                                             "Different thresholds in affiliate_rules.json."],
            "human_approval": "Nothing is sent to the affiliate network. Every action needs a person to approve and carry it out.",
        },
    }


# ---------------------------------------------------------------- stage 6: outputs
def write_csvs(partners, dates, out_dir: Path) -> None:
    cols = ["partner_id", "partner_name", "partner_type", "tier", "tier_reason", "clicks", "orders", "approved_orders",
            "reversed_orders", "approved_revenue_inr", "commission_inr", "fixed_fee_inr", "total_cost_inr",
            "conversion_rate", "aov_inr", "epc_inr", "effective_commission_rate", "contract_commission_rate",
            "reversal_rate", "new_customer_share", "cpa_inr", "roas", "roi", "incrementality_assumption",
            "incremental_roas", "revenue_share", "trend_7d", "flag_codes"]
    with (out_dir / "affiliate_partner_summary.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for p in partners:
            p["flag_codes"] = ";".join(f["code"] for f in p["flags"])
            w.writerow([round(p[c], 4) if isinstance(p.get(c), float) else p.get(c) for c in cols])
    with (out_dir / "affiliate_daily_trend.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date"] + [f"{p['partner_id']}_revenue_inr" for p in partners] + ["total_revenue_inr", "total_clicks"])
        for i, d in enumerate(dates):
            revs = [round(p["daily_revenue"][i], 2) for p in partners]
            w.writerow([d.isoformat()] + revs + [round(sum(revs), 2), int(sum(p["daily_clicks"][i] for p in partners))])


def sparkline(values, spikes_idx=(), w=110, h=26) -> str:
    if not values:
        return ""
    lo, hi = min(values), max(values)
    rng = (hi - lo) or 1
    pts = [(i * w / max(1, len(values) - 1), h - 2 - (v - lo) / rng * (h - 4)) for i, v in enumerate(values)]
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    dots = "".join(f"<circle cx='{pts[i][0]:.1f}' cy='{pts[i][1]:.1f}' r='2.5' fill='#b3261e'/>" for i in spikes_idx)
    return f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}'><polyline points='{path}' fill='none' stroke='#2f5597' stroke-width='1.5'/>{dots}</svg>"


def bubble_chart(partners, rules) -> str:
    W, H, L, B = 560, 300, 50, 36
    xmax = max(p["incremental_roas"] for p in partners) * 1.15
    rmax = max(p["approved_revenue_inr"] for p in partners)
    sx = lambda v: L + v / xmax * (W - L - 16)
    sy = lambda v: H - B - v * (H - B - 14)
    t = rules["tiers"]
    out = [f"<svg viewBox='0 0 {W} {H}' class='bubble' role='img' aria-label='Incremental ROAS vs new customer share'>"]
    for g in [0, 0.25, 0.5, 0.75, 1.0]:
        out.append(f"<line x1='{L}' x2='{W - 16}' y1='{sy(g):.1f}' y2='{sy(g):.1f}' class='grid'/><text x='{L - 6}' y='{sy(g) + 4:.1f}' text-anchor='end' class='ax'>{g:.0%}</text>")
    step = 2 if xmax > 8 else 1
    v = 0
    while v <= xmax:
        out.append(f"<text x='{sx(v):.1f}' y='{H - B + 16}' text-anchor='middle' class='ax'>{v:.0f}</text>")
        v += step
    for val, lab in [(t["pause_below"], "pause"), (t["scale_min"], "scale")]:
        out.append(f"<line x1='{sx(val):.1f}' x2='{sx(val):.1f}' y1='10' y2='{H - B}' class='thr'/><text x='{sx(val) + 4:.1f}' y='20' class='thr-l'>{lab} {val}</text>")
    out.append(f"<text x='{(W + L) / 2:.0f}' y='{H - 4}' text-anchor='middle' class='ax-t'>Estimated incremental ROAS (assumption-based)</text>")
    out.append(f"<text x='12' y='{(H - B) / 2:.0f}' transform='rotate(-90 12 {(H - B) / 2:.0f})' text-anchor='middle' class='ax-t'>New-customer share</text>")
    for p in sorted(partners, key=lambda p: -p["approved_revenue_inr"]):
        r = 6 + 16 * (p["approved_revenue_inr"] / rmax) ** 0.5
        cx, cy = sx(p["incremental_roas"]), sy(p["new_customer_share"] or 0)
        out.append(f"<g><circle cx='{cx:.1f}' cy='{cy:.1f}' r='{r:.1f}' fill='{TIER_COLOR[p['tier']]}' fill-opacity='.55' stroke='{TIER_COLOR[p['tier']]}'/>"
                   f"<text x='{cx:.1f}' y='{cy + 3:.1f}' text-anchor='middle' class='bl'>{p['partner_id']}</text>"
                   f"<title>{html.escape(p['partner_name'])}: est. iROAS {p['incremental_roas']:.1f}, new customers {pct(p['new_customer_share'], 0)}, revenue {inr(p['approved_revenue_inr'])}</title></g>")
    out.append("</svg>")
    return "".join(out)


def bars_chart(partners) -> str:
    mx = max(max(p["approved_revenue_inr"], p["total_cost_inr"]) for p in partners)
    rows = []
    for p in partners:
        rows.append(f"<div class='rc-row'><span class='rc-name'>{html.escape(p['partner_name'])}</span><span class='rc-bars'>"
                    f"<span class='rc-bar rev' style='width:{p['approved_revenue_inr'] / mx * 100:.1f}%'></span>"
                    f"<span class='rc-bar cost' style='width:{p['total_cost_inr'] / mx * 100:.1f}%'></span></span>"
                    f"<span class='rc-val'>{inr_short(p['approved_revenue_inr'])}<br><span class=muted>{inr_short(p['total_cost_inr'])}</span></span></div>")
    return "".join(rows)


def trend_chart(partners, dates) -> str:
    W, H, L, B = 560, 220, 56, 28
    rev = [sum(p["daily_revenue"][i] for p in partners) for i in range(len(dates))]
    mx = max(rev) * 1.1
    sx = lambda i: L + i * (W - L - 10) / max(1, len(dates) - 1)
    sy = lambda v: H - B - v / mx * (H - B - 10)
    pts = " ".join(f"{sx(i):.1f},{sy(v):.1f}" for i, v in enumerate(rev))
    area = f"{sx(0):.1f},{H - B} " + pts + f" {sx(len(rev) - 1):.1f},{H - B}"
    out = [f"<svg viewBox='0 0 {W} {H}' class='trend' role='img' aria-label='Daily approved revenue'>"]
    for g in range(0, 5):
        v = mx * g / 4
        out.append(f"<line x1='{L}' x2='{W - 10}' y1='{sy(v):.1f}' y2='{sy(v):.1f}' class='grid'/><text x='{L - 6}' y='{sy(v) + 4:.1f}' text-anchor='end' class='ax'>{inr_short(v)}</text>")
    for i, d in enumerate(dates):
        if i % 5 == 0:
            out.append(f"<text x='{sx(i):.1f}' y='{H - 8}' text-anchor='middle' class='ax'>{d.strftime('%d %b')}</text>")
    out.append(f"<polygon points='{area}' fill='#2f5597' fill-opacity='.10'/><polyline points='{pts}' fill='none' stroke='#2f5597' stroke-width='2.2'/>")
    out.append("</svg>")
    return "".join(out)


def donut(by_type: dict) -> str:
    total = sum(by_type.values()) or 1
    a0, parts, legend = -90.0, [], []
    import math
    for i, (k, v) in enumerate(by_type.items()):
        sweep = v / total * 360
        a1 = a0 + sweep
        large = 1 if sweep > 180 else 0
        p = lambda a, r: (70 + r * math.cos(math.radians(a)), 70 + r * math.sin(math.radians(a)))
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p(a0, 64), p(a1 - 0.6, 64), p(a1 - 0.6, 40), p(a0, 40)
        c = TYPE_COLOR[i % len(TYPE_COLOR)]
        parts.append(f"<path d='M{x0:.1f},{y0:.1f} A64,64 0 {large} 1 {x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f} A40,40 0 {large} 0 {x3:.1f},{y3:.1f} Z' fill='{c}'><title>{k}: {pct(v / total)}</title></path>")
        legend.append(f"<li><span class=sw style='background:{c}'></span>{html.escape(k.replace('_', ' '))}<b>{pct(v / total, 0)}</b></li>")
        a0 = a1
    return f"<div class=donut><svg viewBox='0 0 140 140' width=150 height=150>{''.join(parts)}</svg><ul>{''.join(legend)}</ul></div>"


def write_html(insights, partners, dates, out_dir: Path) -> None:
    o, a, pr, pj, j = insights["observed"], insights["analysed"], insights["proposed"], insights["projected"], insights["justified"]
    t, k = o["totals"], a["kpis"]
    date_idx = {d.isoformat(): i for i, d in enumerate(dates)}
    rows = []
    for p in partners:
        chips = "".join(f"<span class='chip {'risk' if fl['code'] in RISK_FLAGS else 'note'}' title='{html.escape(fl['detail'])}'>{fl['code'].replace('_', ' ').lower()}</span>" for fl in p["flags"])
        spikes = [date_idx[d] for d in p.get("spike_days", []) if d in date_idx]
        trend = p["trend_7d"]
        rows.append(
            f"<tr><td><b>{html.escape(p['partner_name'])}</b><br><span class=muted>{p['partner_id']} · {p['partner_type'].replace('_', ' ')}</span></td>"
            f"<td><span class=tier style='background:{TIER_COLOR[p['tier']]}'>{p['tier']}</span><div class='muted tr'>{html.escape(p['tier_reason'])}</div></td>"
            f"<td class=num>{int(p['clicks']):,}</td><td class=num>{int(p['approved_orders']):,}</td>"
            f"<td class=num>{inr(p['approved_revenue_inr'])}</td><td class=num>{inr(p['commission_inr'])}</td>"
            f"<td class=num>{p['roas']:.1f}</td><td class=num><b>{p['incremental_roas']:.1f}</b></td>"
            f"<td class=num>{pct(p['reversal_rate'])}</td><td class=num>{pct(p['new_customer_share'], 0)}</td>"
            f"<td class=num><span class='{'up' if (trend or 0) >= 0 else 'down'}'>{'▲' if (trend or 0) >= 0 else '▼'} {pct(abs(trend or 0), 0)}</span></td>"
            f"<td>{sparkline(p['daily_clicks'], spikes)}</td><td>{chips or '<span class=muted>—</span>'}</td></tr>")
    flag_items = "".join(f"<li><span class='chip {'risk' if f['code'] in RISK_FLAGS else 'note'}'>{f['code'].replace('_', ' ').lower()}</span> <b>{html.escape(f['partner_name'])}</b>: {html.escape(f['detail'])}</li>" for f in a["flags"])

    def act_num(x):
        parts = []
        if x.get("projected_cost_saved_inr"):
            parts.append(f"<span class=pos>saves {inr(x['projected_cost_saved_inr'])}</span>")
        if x.get("projected_revenue_at_risk_inr"):
            parts.append(f"<span class=neg>risks {inr(x['projected_revenue_at_risk_inr'])}</span>")
        if x.get("projected_added_revenue_inr"):
            parts.append(f"<span class=pos>+{inr(x['projected_added_revenue_inr'])} revenue</span> for <span class=neg>+{inr(x['projected_added_cost_inr'])}</span> cost")
        return " · ".join(parts) or "<span class=muted>no direct ₹ effect</span>"
    acts = "".join(f"<li><span class=tier style='background:{TIER_COLOR[x['tier']]}'>{x['tier']}</span> <b>{html.escape(x['partner_name'])}</b> — {html.escape(x['action'])}<div class=proj>{act_num(x)}</div></li>" for x in pr["actions"])
    reasoning = "".join(f"<li>{html.escape(s)}</li>" for s in j["reasoning"])
    assumptions = "".join(f"<li>{html.escape(s)}</li>" for s in j["assumptions"])
    risks = "".join(f"<li>{html.escape(s)}</li>" for s in j["risks"])
    tier_counts = "".join(f"<span class=tier style='background:{TIER_COLOR[tn]}'>{tn} {len(v)}</span>" for tn, v in a["tiers"].items())
    doc = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>Affiliate Marketing Dashboard</title><style>{CSS}</style></head><body>
<header><div><h1>Affiliate Marketing Dashboard</h1><p>{o['period']['start']} to {o['period']['end']} · {o['partners']} partners · export <code>{html.escape(o['report_file'])}</code> · rules <code>{o['rules_version']}</code></p></div>
<span class=tag>Sample output · rule-based · not wired to the platform</span></header><main>
<div class=layer-head><span class='layer observed'>Observed</span> Programme totals</div>
<section class=kpis>
 <div class=kpi><div class=kl>Clicks</div><div class=kv>{int(t['clicks']):,}</div></div>
 <div class=kpi><div class=kl>Approved sales</div><div class=kv>{int(t['approved_orders']):,}</div><div class=ks>{int(t['reversed_orders']):,} reversed ({pct(k['reversal_rate'])})</div></div>
 <div class="kpi hl"><div class=kl>Attributed revenue</div><div class=kv>{inr_short(t['approved_revenue_inr'])}</div><div class=ks>{inr(t['approved_revenue_inr'])}</div></div>
 <div class=kpi><div class=kl>Commission paid</div><div class=kv>{inr_short(t['commission_inr'])}</div><div class=ks>{pct(k['effective_commission_rate'])} of revenue</div></div>
 <div class=kpi><div class=kl>Total cost (incl. fees)</div><div class=kv>{inr_short(t['total_cost_inr'])}</div><div class=ks>CPA {inr(k['cpa_inr'])}</div></div>
 <div class=kpi><div class=kl>ROAS / ROI</div><div class=kv>{k['roas']:.1f}x</div><div class=ks>ROI {pct((k['roas'] or 0) - 1, 0)}</div></div>
 <div class=kpi><div class=kl>New customers</div><div class=kv>{pct(k['new_customer_share'], 0)}</div><div class=ks>of approved sales</div></div>
</section>
<section class=grid3>
 <div class=panel><h2><span class='layer observed'>Observed</span> Daily attributed revenue</h2>{trend_chart(partners, dates)}</div>
 <div class=panel><h2><span class='layer analysed'>Analysed</span> Revenue share by partner type</h2>{donut(a['revenue_by_partner_type'])}<p class=muted>Top 3 partners = {pct(k['top3_revenue_share'], 0)} of revenue.</p></div>
 <div class=panel><h2><span class='layer analysed'>Analysed</span> Value vs quality</h2>{bubble_chart(partners, {'tiers': json.loads(json.dumps(RULES_CACHE['tiers']))})}<p class=muted>Bubble size = revenue; colour = tier. Right and high is best.</p></div>
</section>
<section class=grid2>
 <div class=panel><h2><span class='layer observed'>Observed</span> Revenue vs cost by partner</h2><div class=legend2><span><i class=rev></i>Attributed revenue</span><span><i class=cost></i>Commission + fees</span></div>{bars_chart(partners)}</div>
 <div class=panel><h2><span class='layer analysed'>Analysed</span> Flags raised <span class=muted>({len(a['flags'])})</span></h2><ul class=flags>{flag_items}</ul></div>
</section>
<section class=panel><h2><span class='layer analysed'>Analysed</span> Partner leaderboard <span class=tiers>{tier_counts}</span></h2>
<div class=tw><table><thead><tr><th>Partner</th><th>Tier</th><th class=num>Clicks</th><th class=num>Sales</th><th class=num>Revenue</th><th class=num>Commission</th><th class=num>ROAS</th><th class=num>Est. iROAS</th><th class=num>Reversal</th><th class=num>New cust.</th><th class=num>7-day trend</th><th>Daily clicks</th><th>Flags</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class=muted>ROAS = attributed revenue ÷ (commission + fixed fees). Est. iROAS = ROAS × incrementality assumption for the partner type. Red dots on the sparkline = suspect spike days.</p></section>
<section class=grid2>
 <div class=panel><h2><span class='layer proposed'>Proposed</span> Actions for review</h2><ol class=acts>{acts}</ol><p class=muted>{html.escape(pr['constraint'])}</p></div>
 <div class=panel><h2><span class='layer projected'>Projected</span> If every action is approved</h2><p class=muted>{html.escape(pj['_label'])}</p>
  <div class=proj-grid><div><div class=kl>Cost saved</div><div class='kv pos'>{inr(pj['cost_saved_inr'])}</div></div><div><div class=kl>Revenue at risk</div><div class='kv neg'>{inr(pj['revenue_at_risk_inr'])}</div></div>
  <div><div class=kl>Added revenue (scale)</div><div class='kv pos'>{inr(pj['added_revenue_inr'])}</div></div><div><div class=kl>Added cost (scale)</div><div class='kv neg'>{inr(pj['added_cost_inr'])}</div></div></div>
  <div class=net>Programme ROAS <b>{pj['roas_before']:.1f}x</b> &rarr; <b>{pj['roas_after']:.1f}x</b> · cost {inr_short(t['total_cost_inr'])} &rarr; {inr_short(pj['programme_cost_after_inr'])} · revenue {inr_short(t['approved_revenue_inr'])} &rarr; {inr_short(pj['programme_revenue_after_inr'])}</div>
  <h2 style='margin-top:16px'><span class='layer justified'>Justified</span> Why</h2><ul>{reasoning}</ul><h3>Assumptions</h3><ul>{assumptions}</ul><h3>Risks</h3><ul>{risks}</ul><h3>Confidence</h3><p>{html.escape(j['confidence'])}</p><p class=muted>{html.escape(j['human_approval'])}</p></div>
</section>
<p class=muted>Data quality: {o['data_quality']['rows_used']} of {o['data_quality']['rows_in']} rows used · PII-like columns dropped: {', '.join(o['data_quality']['pii_columns_dropped']) or 'none'} · unknown partners: {', '.join(o['data_quality']['unknown_partners']) or 'none'}</p>
</main></body></html>"""
    (out_dir / "affiliate_dashboard.html").write_text(doc, encoding="utf-8")


RULES_CACHE: dict = {}
CSS = """
:root{--brand:#2f5597;--ink:#1f2937;--muted:#5b6474;--line:#dbe4f0;--bg:#f4f6fa}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--bg)}
header{display:flex;justify-content:space-between;align-items:center;padding:20px 28px;background:linear-gradient(120deg,#1e3a6e,#2f5597 60%,#4a74c9);color:#fff}
header h1{margin:0;font-size:22px}header p{margin:4px 0 0;opacity:.85}header code{background:rgba(255,255,255,.15);padding:1px 6px;border-radius:4px}
.tag{background:rgba(255,255,255,.18);padding:6px 12px;border-radius:999px;font-size:12px}
main{padding:20px 28px;display:flex;flex-direction:column;gap:16px;max-width:1500px;margin:0 auto}
.layer-head{display:flex;gap:8px;align-items:center;font-weight:600;margin-bottom:-6px}
.kpis{display:grid;grid-template-columns:repeat(7,1fr);gap:12px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 16px;box-shadow:0 1px 2px rgba(16,24,40,.05)}
.kpi.hl{background:linear-gradient(135deg,#2f5597,#4a74c9);color:#fff;border:none}.kpi.hl .kl,.kpi.hl .ks{color:rgba(255,255,255,.85)}
.kl{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}.kv{font-size:24px;font-weight:700;margin-top:4px}.ks{font-size:12px;color:var(--muted)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}.grid3{display:grid;grid-template-columns:1.2fr .8fr 1.2fr;gap:16px}
.panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px 18px;box-shadow:0 1px 2px rgba(16,24,40,.05)}
h2{font-size:15px;margin:0 0 12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}h3{font-size:13px;margin:10px 0 4px}
.layer{font-size:10px;text-transform:uppercase;letter-spacing:.06em;padding:2px 8px;border-radius:999px;color:#fff;font-weight:600}
.layer.observed{background:#2f5597}.layer.analysed{background:#3f6b2a}.layer.proposed{background:#6b4a8a}.layer.justified{background:#7a5a0c}.layer.projected{background:#666}
svg{max-width:100%;height:auto}.grid{stroke:#eef2f8}.ax{font-size:10px;fill:var(--muted)}.ax-t{font-size:11px;fill:var(--muted)}.thr{stroke:#b9c3d3;stroke-dasharray:4 3}.thr-l{font-size:10px;fill:var(--muted)}.bl{font-size:9px;font-weight:700;fill:#1f2937}
.donut{display:flex;gap:14px;align-items:center}.donut ul{list-style:none;margin:0;padding:0;font-size:12px;flex:1}.donut li{display:flex;align-items:center;gap:6px;margin:4px 0;text-transform:capitalize}.donut li b{margin-left:auto}.sw{width:10px;height:10px;border-radius:3px;display:inline-block}
.legend2{display:flex;gap:16px;font-size:12px;color:var(--muted);margin-bottom:8px}.legend2 i{display:inline-block;width:12px;height:8px;border-radius:2px;margin-right:5px}.legend2 .rev,.rc-bar.rev{background:#2f5597}.legend2 .cost,.rc-bar.cost{background:#f47230}
.rc-row{display:grid;grid-template-columns:150px 1fr 80px;gap:10px;align-items:center;margin:7px 0;font-size:12px}.rc-bars{display:flex;flex-direction:column;gap:3px}.rc-bar{display:block;height:8px;border-radius:999px}.rc-val{text-align:right;font-weight:600}
ul.flags{list-style:none;margin:0;padding:0;font-size:12.5px;max-height:330px;overflow:auto}ul.flags li{padding:7px 0;border-bottom:1px solid #eef2f8}
.chip{display:inline-block;font-size:10.5px;padding:1px 8px;border-radius:999px;margin:1px 2px;font-weight:600;white-space:nowrap}.chip.risk{background:#fde4e2;color:#b3261e}.chip.note{background:#fff4d6;color:#9a6b00}
.tier{display:inline-block;color:#fff;font-size:11px;font-weight:700;padding:2px 10px;border-radius:999px}.tiers{display:inline-flex;gap:6px;margin-left:auto}
.tw{overflow:auto}table{width:100%;border-collapse:collapse;font-size:12.5px}th{text-align:left;font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);border-bottom:1px solid var(--line);padding:8px;white-space:nowrap}
td{padding:8px;border-bottom:1px solid #eef2f8;vertical-align:middle}.num{text-align:right;white-space:nowrap}.tr{font-size:11px;max-width:200px}
.up{color:#2e7d32;font-weight:600}.down{color:#b3261e;font-weight:600}.muted{color:var(--muted);font-size:12px}
ol.acts{margin:0;padding-left:18px}ol.acts li{margin:8px 0}.proj{font-size:12px;margin-top:2px}.pos{color:#2e7d32;font-weight:600}.neg{color:#b3261e;font-weight:600}
.proj-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;background:#f7f7f9;border:1px dashed #c9ced8;border-radius:10px;padding:12px}.proj-grid .kv{font-size:18px}
.net{margin-top:10px;padding:10px 12px;border-radius:10px;background:#eef3fb;font-size:14px}
@media(max-width:1100px){.kpis{grid-template-columns:repeat(3,1fr)}.grid2,.grid3{grid-template-columns:1fr}}
"""


# ---------------------------------------------------------------- entry point
def run(report_path: Path, terms_path: Path, rules: dict, out_dir: Path) -> dict:
    RULES_CACHE.clear()
    RULES_CACHE.update(rules)
    terms = {t["partner_id"]: t for t in load_csv(terms_path)}
    rows, dq = validate(load_csv(report_path), terms, rules)
    if not rows:
        raise SystemExit("No usable rows in the affiliate export.")
    partners, daily, dates = aggregate(rows, terms, rules)
    flag(partners, daily, dates, rules)
    tier(partners, rules)
    actions = propose(partners, rules)
    run_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    insights = build_insights(partners, dates, dq, actions, rules, {"report": report_path, "terms": terms_path}, run_at)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "affiliate_insights.json").write_text(json.dumps(insights, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    write_csvs(partners, dates, out_dir)
    write_html(insights, partners, dates, out_dir)
    return insights


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report")
    ap.add_argument("--terms")
    ap.add_argument("--rules")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    pick = lambda flag, env, default: Path(flag or os.environ.get(env) or default)
    rules = json.loads(pick(args.rules, "AFFILIATE_RULES_PATH", ROOT / "config" / "affiliate_rules.json").read_text(encoding="utf-8"))
    out_dir = pick(args.out, "AFFILIATE_OUTPUT_DIR", ROOT / "output")
    ins = run(pick(args.report, "AFFILIATE_REPORT_PATH", ROOT / "sample_data" / "affiliate_network_report.csv"),
              pick(args.terms, "AFFILIATE_TERMS_PATH", ROOT / "sample_data" / "partner_terms.csv"), rules, out_dir)
    t = ins["observed"]["totals"]
    print(f"{ins['observed']['partners']} partners | revenue {inr(t['approved_revenue_inr'])} | commission {inr(t['commission_inr'])} | "
          f"flags {len(ins['analysed']['flags'])} | tiers { {k: len(v) for k, v in ins['analysed']['tiers'].items()}}")
    print(f"Outputs in {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
