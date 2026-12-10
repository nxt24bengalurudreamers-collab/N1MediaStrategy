"""Channel-level performance and budget mix across DV360 and social platforms. No campaign write operations."""

import math
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from engine import ratio
from sources import SOCIAL_FILES, Campaign, SocialCampaign, SocialLine, cents, money_column, report_date


# Social briefs supply no quality guardrails; reuse the DV360 IO thresholds and label them as an assumption.
QUALITY_LIMITS = {"viewability": 0.70, "ivt": 0.02}
OBJECTIVES = {
    "Awareness": {"social": "Awareness", "dv360": "Awareness", "kpis": ("CPM",)},
    "Conversions": {"social": "Conversions", "dv360": "Conversion", "kpis": ("CPA", "ROAS")},
    "LeadGen": {"social": "LeadGen", "dv360": "Lead gen", "kpis": ("CPL",)},
    "Traffic": {"social": "Traffic", "dv360": "Consideration", "kpis": ("CPC",)},
    "AppInstalls": {"social": "AppInstalls", "dv360": None, "kpis": ("CPI",)},
    "VideoViews": {"social": "VideoViews", "dv360": None, "kpis": ("CPV",)},
}
DV_OBJECTIVE = {spec["dv360"]: name for name, spec in OBJECTIVES.items() if spec["dv360"]}
SOCIAL_OBJECTIVE = {spec["social"]: name for name, spec in OBJECTIVES.items()}
# DV360 line KPIs that measure the same unit as a brief KPI, so their index can drive a volume projection.
DV_KPI_MATCH = {"CPA": {"CPA", "CPL"}, "CPC": {"CPC"}}
CONVERSION_KPIS = {"CPA", "CPL", "CPI"}
# Playbook: market availability overrides the channel decision tree.
UNAVAILABLE = {("IN", "TikTok"): "TikTok is not available in India (playbook: market availability overrides the channel tree)."}
FLOOR = 0.95
MOVEMENT = 0.10
MIN_EVIDENCE_LINES = 2
WEIGHT_CAP = 1.5
UNIT_RESULTS = {"CPM": "thousand impressions", "CPA": "conversions", "CPL": "leads", "CPI": "installs",
                "CPC": "clicks", "CPV": "video views", "ROAS": "conversion value"}
Rows = list[dict[str, str]]


def link(key: str, file: str, detail: str) -> dict[str, str]:
    return {"campaign": key, "file": file, "detail": detail}


def social_period(rows: Rows, spend_key: str, value_key: str) -> dict:
    total = {"spend_cents": sum(cents(r[spend_key]) for r in rows),
             "value": sum(float(r[value_key]) for r in rows)}
    for key, column in (("impressions", "Impressions"), ("clicks", "Clicks"), ("conversions", "Conversions"),
                        ("views", "Video_Views"), ("completes", "Video_Completes")):
        total[key] = sum(int(r[column]) for r in rows)
    for key, column in (("viewable", "Viewability_Pct"), ("ivt", "Invalid_Traffic_Pct")):
        total[key] = sum(int(r["Impressions"]) * float(r[column]) / 100 for r in rows)
    return total


def social_kpi(kpi: str, stats: dict) -> float | None:
    spend = stats["spend_cents"] / 100
    if kpi == "ROAS":
        return ratio(stats["value"], spend)
    if kpi == "CPM":
        return ratio(spend * 1000, stats["impressions"])
    return ratio(spend, stats[{"CPA": "conversions", "CPL": "conversions", "CPI": "conversions",
                               "CPC": "clicks", "CPV": "views"}[kpi]])


def worst_placement(c: SocialCampaign, line_id: str, start: date) -> dict | None:
    spend_key = money_column(c.placements[0], "Spend_")
    splits: dict[str, list[float]] = defaultdict(lambda: [0, 0.0, 0.0, 0])
    for r in c.placements:
        if r["Line_Item_ID"] == line_id and report_date(r["Date"]) >= start:
            impressions = int(r["Impressions"])
            split = splits[r["Placement"]]
            split[0] += impressions
            split[1] += impressions * float(r["Invalid_Traffic_Pct"]) / 100
            split[2] += impressions * float(r["Viewability_Pct"]) / 100
            split[3] += cents(r[spend_key])
    worst = None
    for name, (impressions, ivt, viewable, spend) in splits.items():
        if not impressions:
            continue
        item = {"placement": name, "impressions": impressions, "spend_cents": spend,
                "ivt": ivt / impressions, "viewability": viewable / impressions}
        if (item["ivt"] > QUALITY_LIMITS["ivt"] or item["viewability"] < QUALITY_LIMITS["viewability"]) and (
                worst is None or item["ivt"] - item["viewability"] > worst["ivt"] - worst["viewability"]):
            worst = item
    return worst


def social_line_report(c: SocialCampaign, line: SocialLine, earliest: date, baseline: date) -> dict:
    spend_key = money_column(c.daily[0], "Spend_")
    value_key = money_column(c.daily[0], "Conversion_Value_")
    daily = sorted((r for r in c.daily if r["Line_Item_ID"] == line.id), key=lambda r: r["Date"])
    recent = [r for r in daily if report_date(r["Date"]) >= earliest]
    previous = [r for r in daily if baseline <= report_date(r["Date"]) < earliest]
    latest, prior, flight = (social_period(rows, spend_key, value_key) for rows in (recent, previous, daily))
    actual, reference = social_kpi(line.kpi, latest), social_kpi(line.kpi, prior)
    elapsed, days = (c.as_of - c.start).days + 1, (c.end - c.start).days + 1
    expected = line.budget * elapsed / days
    pacing = flight["spend_cents"] / expected
    cumulative, exhausted = 0, None
    for row in daily:
        cumulative += cents(row[spend_key])
        if cumulative >= line.budget:
            exhausted = report_date(row["Date"])
            break
    early = exhausted is not None and exhausted < c.end
    pace = "over" if pacing > 1.10 or early else "under" if pacing < 0.90 else "on track"
    viewability = ratio(latest["viewable"], latest["impressions"])
    ivt = ratio(latest["ivt"], latest["impressions"])
    guardrails = []
    for key, value, label in (("viewability", viewability, "Viewability"), ("ivt", ivt, "Invalid traffic")):
        limit = QUALITY_LIMITS[key]
        status = "unknown" if value is None else (
            "breach" if (value < limit if key == "viewability" else value > limit) else "pass")
        guardrails.append({"metric": label, "key": key, "value": value, "limit": limit, "status": status})
    flags = []
    if [report_date(r["Date"]) for r in daily] != [c.start + timedelta(days=i) for i in range(elapsed)]:
        flags.append("Daily delivery is missing dates or has duplicate rows.")
    degraded = sorted({(r["Date"], r["Tracking_Status"]) for r in c.conversions
                       if r["Line_Item_ID"] == line.id and r["Tracking_Status"] != "Active"})
    if degraded:
        flags.append(f"Conversion tracking reported '{degraded[0][1]}' from {degraded[0][0]} "
                     f"({len(degraded)} day(s)); conversion KPIs are not trustworthy.")
    if line.kpi in CONVERSION_KPIS and latest["conversions"] == 0 and prior["conversions"] >= 5 and latest["clicks"]:
        flags.append("Possible measurement issue: conversions dropped to zero while clicks continued.")
    low_volume = line.kpi in CONVERSION_KPIS and latest["conversions"] < 5
    index = ((ratio(actual, line.target) if line.higher else ratio(line.target, actual))
             if actual is not None and not low_volume else None)
    good = index >= FLOOR if index is not None else None
    quadrant = None if good is None or flags else (
        ("Q1" if good else "Q2") if pace == "on track" else ("Q3" if good else "Q4"))
    drivers = []
    for name, numerator, denominator, factor in (
        ("CPM", "spend_cents", "impressions", 10), ("CTR", "clicks", "impressions", 1),
        ("Conversions / click", "conversions", "clicks", 1), ("Video completion rate", "completes", "views", 1),
    ):
        if name == "Conversions / click" and line.kpi not in CONVERSION_KPIS | {"ROAS"}:
            continue
        before, after = (ratio(stats[numerator] * factor, stats[denominator]) for stats in (prior, latest))
        if before is not None and after is not None:
            drivers.append({"metric": name, "prior": before, "recent": after, "delta": ratio(after - before, before)})
    return {
        "id": line.id, "name": line.name, "channel": c.platform, "audience": line.audience,
        "kpi": line.kpi, "target": line.target, "higher": line.higher,
        "signed_cents": line.budget, "spent_cents": flight["spend_cents"], "expected_cents": round(expected),
        "pacing": pacing, "pace": pace, "actual": actual, "prior_kpi": reference, "index": index,
        "quadrant": quadrant, "exhausted_date": exhausted.isoformat() if exhausted else None,
        "exhausted_early": early, "latest": latest, "prior": prior,
        "spend_delta": ratio(latest["spend_cents"] - prior["spend_cents"], prior["spend_cents"]),
        "kpi_delta": ratio(actual - reference, reference) if actual is not None and reference is not None else None,
        "guardrails": guardrails, "quality_hold": any(g["status"] != "pass" for g in guardrails),
        "flags": flags, "low_volume": low_volume, "drivers": drivers,
        "placement": worst_placement(c, line.id, earliest),
        "sources": [link(c.id, SOCIAL_FILES["daily"], f"Line {line.id}; {c.start} to {c.as_of}"),
                    link(c.id, SOCIAL_FILES["conversion"], f"Line {line.id}; tracking status"),
                    link(c.id, SOCIAL_FILES["placement"], f"Line {line.id}; {earliest} to {c.as_of}")],
    }


def social_review(c: SocialCampaign) -> dict:
    earliest = c.as_of - timedelta(days=2)
    baseline = earliest - timedelta(days=3)
    return {"lines": [social_line_report(c, line, earliest, baseline) for line in c.lines],
            "recent": [earliest.isoformat(), c.as_of.isoformat()],
            "baseline": [baseline.isoformat(), (earliest - timedelta(days=1)).isoformat()]}


def records(dv: dict[str, Campaign], dv_reports: dict[str, dict],
            social: dict[str, SocialCampaign], social_reports: dict[str, dict]) -> list[dict]:
    """One record per line item, normalized so DV360 and social lines can be grouped by channel."""
    rows = []
    for key, c in dv.items():
        for line in dv_reports[key]["lines"]:
            line = {**line, "sources": [{**s, "campaign": key} for s in line["sources"]]}
            rows.append({"channel": "DV360", "format": line["channel"], "campaign": key, "advertiser": c.advertiser,
                         "market": c.market, "unit": c.currency, "as_of": c.as_of.isoformat(),
                         "objective": DV_OBJECTIVE.get(c.objective), "source": "DV360", "line": line,
                         "window": [dv_reports[key]["recent"], dv_reports[key]["baseline"]]})
    for key, c in social.items():
        for line in social_reports[key]["lines"]:
            rows.append({"channel": c.platform, "format": line["name"], "campaign": key, "advertiser": c.advertiser,
                         "market": c.market, "unit": c.unit, "as_of": c.as_of.isoformat(),
                         "objective": SOCIAL_OBJECTIVE.get(c.objective), "source": "Social", "line": line,
                         "window": [social_reports[key]["recent"], social_reports[key]["baseline"]]})
    return rows


def kpi_trend(line: dict) -> float | None:
    """KPI change signed so that positive is better for both cost and return KPIs."""
    if line["kpi_delta"] is None:
        return None
    return line["kpi_delta"] if line["higher"] else -line["kpi_delta"]


def finding(record: dict) -> dict | None:
    line = record["line"]
    base = {"campaign": record["campaign"], "advertiser": record["advertiser"], "line": line["id"],
            "name": line["name"], "sources": line["sources"]}
    if line["flags"]:
        return {**base, "severity": 1, "type": "Data QA", "text": line["flags"][0]}
    breach = [g for g in line["guardrails"] if g["status"] == "breach"]
    if breach:
        text = "; ".join(f"{g['metric']} {100 * g['value']:.1f}% vs limit {100 * g['limit']:.1f}%" for g in breach)
        if line.get("placement"):
            p = line["placement"]
            text += (f". Worst placement: {p['placement']} (IVT {100 * p['ivt']:.1f}%, "
                     f"viewability {100 * p['viewability']:.1f}%)")
        return {**base, "severity": 2, "type": "Quality", "text": text}
    if line["exhausted_early"]:
        return {**base, "severity": 3, "type": "Pacing", "text": f"Budget exhausted early on {line['exhausted_date']}."}
    trend = kpi_trend(line)
    if trend is not None and trend <= -MOVEMENT:
        moves = sorted(line["drivers"], key=lambda d: -abs(d["delta"] or 0))
        driver = f" Largest driver move: {moves[0]['metric']} {100 * moves[0]['delta']:+.1f}%." if moves else ""
        return {**base, "severity": 4, "type": "KPI decline",
                "text": f"{line['kpi']} worsened {100 * abs(line['kpi_delta']):.1f}% vs prior 3 days.{driver}"}
    if line["pace"] != "on track":
        return {**base, "severity": 5, "type": "Pacing",
                "text": f"{line['pace'].capitalize()}-pacing at {100 * line['pacing']:.1f}% of even spend."}
    return None


def channel_status(lines: list[dict], index: float | None) -> str:
    if sum(bool(line["flags"]) for line in lines) * 2 >= len(lines):
        return "Fix tracking first"
    if sum(line["quality_hold"] for line in lines) * 2 > len(lines):
        return "Fix quality first"
    if index is None:
        return "Insufficient evidence"
    return "Meeting target" if index >= FLOOR else "Below target"


def mid(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return median(values) if values else None


def channel_summary(all_records: list[dict], objective: str | None = None) -> dict:
    if objective is not None and objective not in OBJECTIVES:
        raise ValueError("Unknown objective.")
    selected = [r for r in all_records if objective is None or r["objective"] == objective]
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in selected:
        groups[r["channel"]].append(r)
    channels = []
    for name, items in groups.items():
        lines = [r["line"] for r in items]
        clean = [line["index"] for line in lines if line["index"] is not None and not line["flags"]]
        index = mid(clean)
        campaigns: dict[str, list[dict]] = defaultdict(list)
        for r in items:
            campaigns[r["campaign"]].append(r)
        findings = sorted(filter(None, map(finding, items)), key=lambda f: (f["severity"], f["campaign"]))
        channels.append({
            "channel": name, "campaigns": len(campaigns), "lines": len(lines), "scored": len(clean),
            "index": index, "meeting": ratio(sum(i >= FLOOR for i in clean), len(clean)),
            "pacing": mid([line["pacing"] for line in lines]),
            "pace": {p: sum(line["pace"] == p for line in lines) for p in ("under", "on track", "over")},
            "quality_holds": sum(line["quality_hold"] for line in lines),
            "data_qa": sum(bool(line["flags"]) for line in lines),
            "spend_delta": mid([line["spend_delta"] for line in lines]),
            "kpi_trend": mid([kpi_trend(line) for line in lines]),
            "drivers": {metric: mid([d["delta"] for line in lines for d in line["drivers"] if d["metric"] == metric])
                        for metric in ("CPM", "CTR", "Conversions / click", "Video completion rate")},
            "units": sorted({r["unit"] for r in items}), "objectives": sorted({r["objective"] or "Unmapped" for r in items}),
            "status": channel_status(lines, index),
            "findings": findings[:6], "finding_count": len(findings),
            "campaign_rows": [{
                "campaign": key, "advertiser": rows[0]["advertiser"], "market": rows[0]["market"],
                "objective": rows[0]["objective"], "unit": rows[0]["unit"], "as_of": rows[0]["as_of"],
                "source": rows[0]["source"], "kpis": sorted({r["line"]["kpi"] for r in rows}),
                "spent_cents": sum(r["line"]["spent_cents"] for r in rows),
                "signed_cents": sum(r["line"]["signed_cents"] for r in rows),
                "pacing": ratio(sum(r["line"]["spent_cents"] for r in rows),
                                sum(r["line"]["expected_cents"] for r in rows)),
                "index": mid([r["line"]["index"] for r in rows if not r["line"]["flags"]]),
                "quadrants": [r["line"]["quadrant"] or "Unscored" for r in rows],
                "quality_holds": sum(r["line"]["quality_hold"] for r in rows),
                "data_qa": sum(bool(r["line"]["flags"]) for r in rows),
                "warning": UNAVAILABLE.get((rows[0]["market"], name)),
            } for key, rows in sorted(campaigns.items())],
        })
    channels.sort(key=lambda c: (c["index"] is None, -(c["index"] or 0)))
    return {
        "objective": objective, "channels": channels, "floor": FLOOR, "movement_threshold": MOVEMENT,
        "notes": [
            "Observed only. Every channel row is built from line-item reports: recent 3 days vs the prior 3 days, as of each campaign's own report date.",
            "KPI index = target / actual for cost KPIs and actual / target for ROAS or completion rate, so channels with different KPIs and currencies can be compared. Index 0.95+ meets target.",
            "Spend is never summed across currencies. Pacing = flight-to-date spend / even planned spend; 90-110% is on track.",
            "Social quality limits (viewability 70%, IVT 2%) are borrowed from the DV360 IO guardrails because the social briefs supply none.",
            "Lines with tracking or data-QA flags are excluded from the channel KPI index. Driver changes are arithmetic breakdowns, not causal proof.",
        ],
    }


def catalog(all_records: list[dict]) -> dict:
    objectives = {}
    for name, spec in OBJECTIVES.items():
        pool = [r for r in all_records if r["objective"] == name]
        targets = {kpi: mid([r["line"]["target"] for r in pool if r["source"] == "Social" and r["line"]["kpi"] == kpi])
                   for kpi in spec["kpis"]}
        objectives[name] = {"kpis": list(spec["kpis"]), "targets": targets,
                            "channels": sorted({r["channel"] for r in pool})}
    return {"objectives": objectives, "channels": sorted({r["channel"] for r in all_records}),
            "markets": sorted({r["market"] for r in all_records}),
            "currencies": ["INR", "USD", "EUR", "GBP", "AUD", "JPY", "SGD", "CAD", "BRL"]}


def capped_allocation(total: int, weights: dict[str, float], cap: int) -> dict[str, int]:
    """Split whole planning units in proportion to weight; no key may exceed the cap."""
    allocation = dict.fromkeys(weights, 0)
    active = {key for key, weight in weights.items() if weight > 0}
    remaining = total
    while remaining > 0 and active:
        weight_sum = sum(weights[key] for key in active)
        shares = {key: remaining * weights[key] / weight_sum for key in active}
        capped = {key for key in active if allocation[key] + shares[key] >= cap}
        if not capped:
            floors = {key: math.floor(share) for key, share in shares.items()}
            order = sorted(active, key=lambda key: (floors[key] - shares[key], key))
            for key in order[:remaining - sum(floors.values())]:
                floors[key] += 1
            for key, amount in floors.items():
                allocation[key] += amount
            break
        for key in sorted(capped):
            remaining -= cap - allocation[key]
            allocation[key] = cap
            active.discard(key)
    return allocation


def project(kpi: str, target: float, amount_cents: int, kpi_index: float | None, currency: str) -> dict | None:
    """Linear target-equivalent volume: amount / (target / observed index). Not a forecast."""
    if kpi_index is None or not amount_cents:
        return None
    if kpi == "ROAS":
        return {"value": amount_cents / 100 * target * kpi_index, "unit": f"{currency} conversion value",
                "rate": target * kpi_index}
    cost = target / kpi_index
    return {"value": amount_cents / 100 / cost * (1000 if kpi == "CPM" else 1),
            "unit": "impressions" if kpi == "CPM" else UNIT_RESULTS[kpi], "rate": cost}


def channel_plan(all_records: list[dict], objective: str, kpi: str, target: float, budget: int,
                 currency: str, max_share: float, excluded: list[str], market: str = "") -> dict:
    if objective not in OBJECTIVES:
        raise ValueError("Choose a supported objective.")
    if kpi not in OBJECTIVES[objective]["kpis"]:
        raise ValueError(f"{objective} supports: {', '.join(OBJECTIVES[objective]['kpis'])}.")
    if not (target > 0 and math.isfinite(target)):
        raise ValueError("Enter a positive KPI target.")
    if not 0.2 <= max_share <= 1:
        raise ValueError("Maximum channel share must be between 20% and 100%.")
    pool = [r for r in all_records if r["objective"] == objective]
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in pool:
        groups[r["channel"]].append(r)
    if set(excluded) - set(groups):
        raise ValueError("Excluded channels must come from the objective's evidence.")
    candidates, rejected = {}, []
    for channel, items in sorted(groups.items()):
        lines = [r["line"] for r in items]
        evidence = [r for r in items if r["line"]["index"] is not None and not r["line"]["flags"]]
        index = mid([r["line"]["index"] for r in evidence])
        quality_pass = sum(not line["quality_hold"] for line in lines) / len(lines)
        info = {"channel": channel, "index": index, "quality_pass": quality_pass, "lines": len(lines),
                "evidence_lines": len(evidence), "data_qa": sum(bool(line["flags"]) for line in lines),
                "campaigns": sorted({r["campaign"] for r in items})}
        if channel in excluded:
            rejected.append({**info, "reason": "Excluded by the planner."})
        elif (market, channel) in UNAVAILABLE:
            rejected.append({**info, "reason": UNAVAILABLE[(market, channel)]})
        elif len(evidence) < MIN_EVIDENCE_LINES:
            rejected.append({**info, "reason": f"Fewer than {MIN_EVIDENCE_LINES} scored lines without data-QA flags."})
        elif quality_pass == 0:
            rejected.append({**info, "reason": "Every observed line breaches a quality guardrail."})
        else:
            matched = [r["line"]["index"] for r in evidence
                       if (r["line"]["kpi"] == kpi if r["source"] == "Social"
                           else kpi in DV_KPI_MATCH.get(r["line"]["kpi"], set()))]
            candidates[channel] = {**info, "weight": min(index, WEIGHT_CAP) * quality_pass,
                                   "kpi_index": mid(matched), "kpi_lines": len(matched),
                                   "sources": [s for r in evidence for s in r["line"]["sources"][:1]]}
    if not candidates:
        reasons = "; ".join(f"{r['channel']}: {r['reason']}" for r in rejected)
        raise ValueError(f"No channel qualifies for this brief. {reasons}")
    share = max(max_share, 1 / len(candidates))
    units = budget // 100
    cap = math.ceil(units * share - 1e-9)
    amounts = capped_allocation(units, {k: v["weight"] for k, v in candidates.items()}, cap)
    rows = []
    for channel, info in sorted(candidates.items(), key=lambda item: -amounts[item[0]]):
        amount = amounts[channel] * 100
        projection = project(kpi, target, amount, info["kpi_index"], currency)
        rows.append({**info, "amount_cents": amount, "share": ratio(amount, budget), "projection": projection})
    total = sum(row["amount_cents"] for row in rows)
    return {
        "objective": objective, "kpi": kpi, "target": target, "currency": currency, "market": market,
        "max_share": share,
        "ceiling_cents": budget, "total_cents": total, "unallocated_cents": budget - total,
        "rows": rows, "excluded": rejected,
        "assumptions": [
            f"Budget ceiling is a hard limit; no channel receives more than {100 * share:.0f}% of it"
            + (" (raised to an equal split because fewer channels qualified)." if share > max_share else "."),
            "Channel weight = observed median KPI index (capped at 1.5) x share of lines passing quality guardrails. Lines with tracking or data-QA flags are excluded from evidence.",
            f"Projected {UNIT_RESULTS[kpi]} = allocation / (your {kpi} target / observed index). This assumes linear scaling, no saturation and that past performance against target carries over. It is not a forecast model.",
            "Indices are unit-free, so evidence from different currencies and markets is comparable; spend amounts are not converted or summed across currencies.",
            "DV360 evidence is mapped by objective (Consideration maps to Traffic, Lead gen to LeadGen). DV360 lines only drive projections when their KPI measures the same unit (CPA for CPA/CPL, CPC for CPC).",
            "Evidence comes from synthetic historical campaigns of other advertisers, not from this brief's audience or market.",
        ],
    }


def plan_snapshot(plan: dict, as_of: str) -> dict:
    funded = ", ".join(f"{r['channel']} {100 * r['share']:.0f}%" for r in plan["rows"])
    held = "; ".join(f"{r['channel']}: {r['reason']}" for r in plan["excluded"]) or "none"
    return {
        "kind": "channel_mix",
        "brief": {"id": f"MIX-{plan['objective']}", "advertiser": f"{plan['objective']} channel mix",
                  "currency": plan["currency"], "as_of": as_of},
        "plan": plan,
        "proposal": {
            "title": f"Fund {plan['objective']} across {len(plan['rows'])} channel(s)",
            "proposal": f"Allocate {plan['currency']} {plan['total_cents'] / 100:,.0f} as: {funded}. Not funded: {held}.",
            "projection": "Projected volumes are target-equivalent estimates from observed KPI indices, not measured results.",
            "budget_delta_cents": 0,
            "sources": [s for r in plan["rows"] for s in r["sources"][:2]],
        },
    }
