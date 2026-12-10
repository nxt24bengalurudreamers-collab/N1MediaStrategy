"""Deterministic planning and in-flight analysis. No campaign write operations."""

from collections import defaultdict
from datetime import date, timedelta
from typing import Iterable

from sources import BRIEF, CHANGES, DAILY, FLOODLIGHT, SETTINGS, SUPPLY, VERIFY, Campaign, Line, cents, report_date


ROLES = {
    "Connected TV": "Premium video reach",
    "Video": "Full video views and consideration",
    "YouTube & partners": "Video reach extension",
    "Display": "Prospecting, contextual reach or retargeting as specified on each line",
}
COUNTS = {
    "impressions": "Impressions", "clicks": "Clicks", "conversions": "Total Conversions",
    "measurable": "Active View: Measurable Impressions", "viewable": "Active View: Viewable Impressions",
    "starts": "Starts (Video)", "completes": "Complete Views (Video)",
}
QUALITY = {"viewability": "Active View viewability", "ivt": "Invalid traffic", "brand_safety": "Brand unsafe"}
ReportRows = list[dict[str, str]]


def ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def period(rows: ReportRows) -> dict[str, int]:
    totals = {key: sum(int(row[column] or 0) for row in rows) for key, column in COUNTS.items()}
    return {**totals, "spend_cents": sum(cents(row["Revenue (Adv Currency)"]) for row in rows)}


def kpi_value(name: str, stats: dict[str, int]) -> float | None:
    if name == "Video completion rate":
        return ratio(stats["completes"], stats["starts"])
    denominator, factor = {
        "CPA": ("conversions", 1), "CPC": ("clicks", 1), "vCPM": ("viewable", 1000),
        "CPCV": ("completes", 1), "CPV": ("completes", 1),
    }[name]
    return ratio(stats["spend_cents"] * factor / 100, stats[denominator])


def weighted_allocation(available: int, caps: dict[str, int], unit: int = 1) -> dict[str, int]:
    """Allocate at most the combined caps, rounding in the currency's planning unit."""
    total = sum(caps.values()) // unit
    amount = min(available // unit, total)
    if not total:
        return dict.fromkeys(caps, 0)
    shares = {key: divmod(amount * (cap // unit), total) for key, cap in caps.items()}
    result = {key: part for key, (part, _) in shares.items()}
    order = sorted(shares, key=lambda key: (-shares[key][1], key))
    for key in order[:amount - sum(result.values())]:
        result[key] += 1
    return {key: part * unit for key, part in result.items()}


def group_plan(rows: Iterable[dict]) -> list[dict]:
    groups: dict[tuple[str, str], int] = defaultdict(int)
    for row in rows:
        groups[(row["channel"], row["platform"])] += row["amount_cents"]
    return [{"channel": channel, "platform": platform, "amount_cents": amount}
            for (channel, platform), amount in sorted(groups.items(), key=lambda entry: -entry[1])]


def money_input(raw: str, ceiling: int, currency: str) -> int:
    try:
        value = cents(raw)
    except ArithmeticError as error:
        raise ValueError(f"Enter a valid budget in {currency}.") from error
    if value <= 0 or value > ceiling:
        raise ValueError(f"Budget must be positive and no greater than the signed {currency} {ceiling / 100:,.2f}.")
    if currency == "JPY" and value % 100:
        raise ValueError("Planning budgets in JPY must use whole yen.")
    return value


def evidence(campaign: Campaign, file: str, detail: str) -> dict[str, str]:
    return {"file": file, "path": f"{campaign.folder}/{file}", "detail": detail}


def campaign_brief(campaign: Campaign) -> dict:
    return {
        "id": campaign.id, "advertiser": campaign.advertiser, "objective": campaign.objective,
        "market": campaign.market, "currency": campaign.currency, "basis": campaign.basis,
        "start": campaign.start.isoformat(), "end": campaign.end.isoformat(),
        "as_of": campaign.as_of.isoformat(), "stage": campaign.stage, "signed_cents": campaign.budget,
        "audiences": sorted({line.audience for line in campaign.lines}), "conversion": campaign.conversion,
        "io_budgets": campaign.io_budgets, "guardrails": campaign.quality_limits,
    }


def dv_plan(campaign: Campaign, budget: int, audience: str = "") -> dict:
    if not 0 < budget <= campaign.budget or (campaign.currency == "JPY" and budget % 100):
        raise ValueError("Submitted ceiling violates the signed campaign budget or currency precision.")
    if audience and audience not in {line.audience for line in campaign.lines}:
        raise ValueError("Select an audience from the supplied DV360 settings.")
    eligible = [line for line in campaign.lines if not audience or line.audience == audience]
    locked = {line.id: line.budget for line in campaign.lines if line.deal}
    if not locked.keys() <= {line.id for line in eligible}:
        raise ValueError("This audience would exclude a deal-backed line. Retain all signed audiences.")
    if budget < sum(locked.values()):
        raise ValueError("This ceiling cannot cover the full signed amount of the deal-backed lines.")
    caps = {line.id: line.budget for line in eligible if line.id not in locked}
    allocations = {**locked, **weighted_allocation(budget - sum(locked.values()), caps,
                                                   100 if campaign.currency == "JPY" else 1)}
    rows = []
    for line in eligible:
        amount = allocations[line.id]
        if not amount:
            continue
        rows.append({
            "id": line.id, "name": line.name, "io_id": line.io_id, "channel": line.channel,
            "platform": "DV360", "amount_cents": amount, "signed_cents": line.budget,
            "role": ROLES[line.channel], "geo": line.geo, "audience": line.audience,
            "frequency": line.frequency, "deal": line.deal, "kpi": line.kpi, "target": line.target,
            "modeled_units": (
                None if line.higher else round(amount / 100 / line.target * (1000 if line.kpi == "vCPM" else 1))
            ),
            "unit": {"CPA": campaign.conversion, "CPC": "clicks", "vCPM": "viewable impressions",
                     "CPCV": "completed views", "CPV": "completed views",
                     "Video completion rate": "completions"}[line.kpi],
        })
    if not rows:
        raise ValueError("No line can be funded under the selected audience and ceiling.")
    amount = sum(row["amount_cents"] for row in rows)
    return {
        "ceiling_cents": budget, "total_cents": amount, "unallocated_cents": budget - amount,
        "rows": rows, "groups": group_plan(rows),
        "assumptions": [
            "Preserve the signed objective, market, flight, IO and line caps. Deal-backed lines are held at their full signed amount because flexibility was not supplied.",
            "Within the submitted ceiling, distribute flexible budget in signed proportions across eligible lines. Do not invent inventory or force unallocated funds into another line.",
            "Indicative volumes use allocation divided by signed target (vCPM uses thousands). They are target-equivalent estimates, not measured results, guaranteed reach, or an inventory forecast.",
            "Audience and geography come from supplied settings and logged targeting; they are not an independent availability or contract-signoff check.",
        ],
        "sources": [evidence(campaign, BRIEF, "IO Summary, Insertion Orders and Line Items"),
                    evidence(campaign, SETTINGS, "Audience, geography, formats and private deals"),
                    evidence(campaign, CHANGES, "Targeting changes recorded by the export as-of date")],
    }


def cross_platform_plan(example: dict, budget: int) -> dict:
    if not 0 < budget <= example["working_cents"]:
        raise ValueError("Submitted ceiling violates the worked brief's working-media budget.")
    amounts = weighted_allocation(budget, {r["id"]: r["working_cents"] for r in example["lines"]})
    rows = [{**r, "amount_cents": amounts[r["id"]],
             "modeled_units": round(amounts[r["id"]] / 100 / r["rate"] * (1000 if r["buy"] == "CPM" else 1))}
            for r in example["lines"] if amounts[r["id"]]]
    return {"ceiling_cents": budget, "total_cents": sum(amounts.values()), "unallocated_cents": 0,
            "rows": rows, "groups": group_plan(rows),
            "assumptions": [
                "Budget basis is working media after fees, not the gross authorization. Preserve the worked-brief split and every line cap; keep dates and channels unchanged.",
                "Indicative clicks use spend / CPC; indicative impressions use spend / CPM x 1,000. Use the brief's rates, not historic or current inventory prices.",
                "No observed delivery, deduplicated reach, or cross-platform conversion forecast is available. Do not compare these results with DS01-DS05.",
            ]}


def line_report(campaign: Campaign, line: Line, earliest: date, baseline_start: date, days: int) -> dict:
    def select(rows: ReportRows, start: date) -> ReportRows:
        return [r for r in rows if r["Line Item ID"] == line.id and report_date(r["Date"]) >= start]

    daily = select(campaign.daily, campaign.start)
    recent = select(daily, earliest)
    previous = [r for r in daily if baseline_start <= report_date(r["Date"]) < earliest]
    latest, prior, flight = period(recent), period(previous), period(daily)
    actual, reference = kpi_value(line.kpi, latest), kpi_value(line.kpi, prior)
    verification = select(campaign.verification, earliest)
    monitored = sum(int(r["Monitored Impressions"]) for r in verification)
    viewability = ratio(latest["viewable"], latest["measurable"]) if line.channel != "Connected TV" else None
    ivt = ratio(sum(int(r["IVT Impressions"]) for r in verification), monitored)
    unsafe = ratio(sum(int(r["Brand Unsafe Impressions"]) for r in verification), monitored)
    guardrails = []
    for key, value in (("viewability", viewability), ("ivt", ivt), ("brand_safety", unsafe)):
        limit = campaign.quality_limits[key]
        status = "not applicable" if key == "viewability" and line.channel == "Connected TV" else "unknown"
        if value is not None:
            status = "breach" if (value < limit if key == "viewability" else value > limit) else "pass"
        guardrails.append({"metric": QUALITY[key], "key": key, "value": value, "limit": limit, "status": status})
    elapsed = (campaign.as_of - campaign.start).days + 1
    expected = line.budget * elapsed / days
    pacing = flight["spend_cents"] / expected
    cumulative = 0
    exhausted = None
    for row in sorted(daily, key=lambda r: r["Date"]):
        cumulative += cents(row["Revenue (Adv Currency)"])
        if cumulative >= line.budget:
            exhausted = report_date(row["Date"])
            break
    early = exhausted is not None and exhausted < campaign.end
    pace = "over" if pacing > 1.10 or early else "under" if pacing < 0.90 else "on track"
    recent_dates = {earliest + timedelta(days=i) for i in range(3)}
    all_dates = {campaign.start + timedelta(days=i) for i in range(elapsed)}
    main = [r for r in select(campaign.floodlight, earliest)
            if r["Floodlight Activity Name"] == campaign.conversion]
    counts = {r["Date"]: int(r["Total Conversions"]) for r in recent}
    floodlight_ok = len(main) == len(counts) and all(
        counts.get(r["Date"]) == int(r["Total Conversions"]) for r in main
    ) and len({r["Date"] for r in main}) == len(counts)
    flags = []
    if len(daily) != elapsed or {report_date(r["Date"]) for r in daily} != all_dates:
        flags.append("Daily delivery is missing dates or has duplicate rows.")
    if len(verification) != 3 or {report_date(r["Date"]) for r in verification} != recent_dates:
        flags.append("Recent third-party verification coverage is incomplete.")
    if not floodlight_ok:
        flags.append("Daily main Floodlight conversions do not reconcile.")
    if line.kpi == "CPA" and latest["conversions"] == 0 and prior["conversions"] >= 5 and latest["clicks"] > 0:
        flags.append("Possible measurement issue: conversions dropped to zero while clicks continued.")
    low_volume = line.kpi == "CPA" and latest["conversions"] < 5
    index = ((ratio(actual, line.target) if line.higher else ratio(line.target, actual))
             if actual is not None and not low_volume else None)
    good = index >= campaign.kpi_floor if index is not None else None
    quadrant = None if good is None or flags else (
        ("Q1" if good else "Q2") if pace == "on track" else ("Q3" if good else "Q4"))
    spend_delta = ratio(latest["spend_cents"] - prior["spend_cents"], prior["spend_cents"])
    kpi_delta = ratio(actual - reference, reference) if actual is not None and reference is not None else None
    drivers = []
    for name, numerator, denominator, factor in (
        ("CPM", "spend_cents", "impressions", 10),
        ("CTR", "clicks", "impressions", 1),
        ("Conversions / click", "conversions", "clicks", 1),
        ("Video completion rate", "completes", "starts", 1),
    ):
        if name == "Conversions / click" and line.kpi != "CPA":
            continue
        before, after = (ratio(row[numerator] * factor, row[denominator]) for row in (prior, latest))
        if before is not None and after is not None:
            drivers.append({"metric": name, "prior": before, "recent": after,
                            "delta": ratio(after - before, before)})
    return {
        "id": line.id, "name": line.name, "channel": line.channel, "geo": line.geo,
        "audience": line.audience, "kpi": line.kpi, "target": line.target, "higher": line.higher,
        "signed_cents": line.budget, "spent_cents": flight["spend_cents"],
        "expected_cents": round(expected), "remaining_cents": max(0, line.budget - flight["spend_cents"]),
        "pacing": pacing, "pace": pace, "actual": actual, "prior_kpi": reference, "index": index,
        "quadrant": quadrant, "exhausted_date": exhausted.isoformat() if exhausted else None,
        "exhausted_early": early, "latest": latest, "prior": prior,
        "spend_delta": spend_delta, "kpi_delta": kpi_delta,
        "guardrails": guardrails, "quality_hold": any(g["status"] in {"breach", "unknown"} for g in guardrails),
        "flags": flags, "low_volume": low_volume, "drivers": drivers,
        "sources": [evidence(campaign, DAILY, f"Line {line.id}; flight start through {campaign.as_of}"),
                    evidence(campaign, VERIFY, f"Line {line.id}; {earliest} to {campaign.as_of}"),
                    evidence(campaign, FLOODLIGHT, f"Line {line.id}; main activity: {campaign.conversion}")],
    }


def below_viewability(campaign: Campaign, line_id: str, start: date) -> dict | None:
    splits: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for row in campaign.supply:
        if row["Line Item ID"] == line_id and report_date(row["Date"]) >= start:
            counts = splits[(row["Exchange"], row["Inventory Source"])]
            counts[0] += int(row["Active View: Measurable Impressions"])
            counts[1] += int(row["Active View: Viewable Impressions"])
    for (exchange, inventory), (measured, views) in sorted(splits.items(), key=lambda entry: -entry[1][0]):
        if measured and views / measured < campaign.quality_limits["viewability"]:
            return {"exchange": exchange, "inventory": inventory, "measured": measured, "value": views / measured}
    return None


def recommend(campaign: Campaign, rows: list[dict], start: date) -> dict:
    change_lines = {r["Entity ID"] for r in campaign.changes if r["Field"] in {
        "Geography Targeting - Include", "Audience Targeting - Include"}}
    caution = next((r for r in rows if r["flags"]), None)
    exhausted = next((r for r in rows if r["exhausted_early"]), None)
    scope = min((r for r in rows if r["id"] in change_lines and r["pace"] == "under"),
                key=lambda r: r["pacing"], default=None)
    quality = [r for r in rows if r["quality_hold"]]
    weak_quality = min(quality, key=lambda r: (r["index"] is None, r["index"] or 0), default=None)
    affected = caution or exhausted or scope or weak_quality or rows[0]
    supply = None
    if campaign.as_of >= campaign.end:
        action, title = "closeout", "Close out the flight; prevent early exhaustion next time"
        proposal = ("Do not reopen or shift this flight. Reconcile final spend and conversions. In the next brief, "
                    "retain even pacing unless a reviewer explicitly approves an exception; alert before a line exhausts.")
        expected = "Candidate prevention for a future flight; no delivery or savings projected for this closed flight."
    elif caution:
        action, title = "data_qa", "Resolve the data issue before changing media"
        proposal = "Reconcile report days, verification and the main conversion activity. Keep budgets and bids unchanged."
        expected = "No outcome estimate while the evidence is incomplete."
    elif exhausted:
        action, title = "pacing_qa", "Investigate early budget exhaustion"
        proposal = "Check change history and remaining budget with the trader. Do not add funds or bypass the signed cap."
        expected = "No outcome estimate. Pacing must be resolved first."
    elif scope:
        action, title = "targeting_test", "Review the restricted targeting before scaling"
        proposal = ("Ask the planner to confirm the logged geography and audience constraints. If authorized and "
                    "viewability passes, test one eligible reach lever inside those restrictions, not a budget increase.")
        expected = "Wider eligible supply may improve pacing; magnitude and effect on CPA are unknown."
    elif weak_quality:
        action, title = "quality_test", "Investigate delivery quality before reallocating"
        supply = below_viewability(campaign, affected["id"], start)
        if supply:
            proposal = (f"Validate the below-floor {supply['exchange']} / {supply['inventory']} split at placement level. "
                        "If independently confirmed, test excluding offending placements on this line; hold budget, "
                        "bids, frequency caps and deal terms fixed.")
        else:
            proposal = "Validate the quality split with the trader and verification vendor. Hold all media settings fixed pending QA."
        expected = "Excluding verified low-quality supply may improve quality but reduce volume. No uplift is established."
    else:
        action, title = "monitor", "Hold budgets and monitor delivery"
        proposal = "Review the weakest line with the trader and validate a likely lever before drafting a setting change."
        expected = "No incremental outcome projected for a hold."
    related = [r for r in campaign.changes if r["Entity ID"] == affected["id"]]
    sources = [*affected["sources"],
               evidence(campaign, BRIEF, "Signed cap, KPI target and guardrails"),
               evidence(campaign, CHANGES, f"Direct line-item changes for {affected['id']}; timing is not causation")]
    if supply:
        sources.append(evidence(campaign, SUPPLY, f"Line {affected['id']}; {start} through {campaign.as_of}"))
    return {
        "action": action, "title": title, "line_id": affected["id"], "line_name": affected["name"],
        "proposal": proposal, "projection": expected, "sources": sources, "supply": supply,
        "changes": related, "budget_delta_cents": 0, "requires_approval": True, "execution": "not connected",
        "success_check": ("Reconcile pacing changes and exhausted dates in the end-of-campaign review."
                          if campaign.as_of >= campaign.end else
                          "Review the next three complete delivery days against signed pacing, KPI and quality limits. "
                          "Verify weekly frequency in-platform. Stop and review if any guardrail or pacing worsens."),
    }


def review(campaign: Campaign) -> dict:
    days = (campaign.end - campaign.start).days + 1
    earliest = campaign.as_of - timedelta(days=2)
    baseline = earliest - timedelta(days=3)
    lines = [line_report(campaign, line, earliest, baseline, days) for line in campaign.lines]
    daily: dict[str, int] = defaultdict(int)
    for row in campaign.daily:
        daily[report_date(row["Date"]).isoformat()] += cents(row["Revenue (Adv Currency)"])
    elapsed = (campaign.as_of - campaign.start).days + 1
    spent = sum(row["spent_cents"] for row in lines)
    return {
        "days_left": days - elapsed, "spent_cents": spent, "expected_cents": round(campaign.budget * elapsed / days),
        "remaining_cents": max(0, campaign.budget - spent), "lines": lines,
        "recent": [earliest.isoformat(), campaign.as_of.isoformat()],
        "baseline": [baseline.isoformat(), (earliest - timedelta(days=1)).isoformat()],
        "movement_threshold": 0.10, "kpi_floor": campaign.kpi_floor,
        "trend": [{"date": date_.isoformat(), "spend_cents": daily.get(date_.isoformat())}
                  for date_ in (campaign.start + timedelta(days=i) for i in range(elapsed))],
        "daily_expected_cents": round(campaign.budget / days),
        "draft": recommend(campaign, lines, earliest),
        "notes": [
            "Observed spend is advertiser-billed Revenue (Adv Currency), not Media Cost. Compare adjacent three-day windows and flag absolute changes of 10% or more.",
            "Pacing uses cumulative spend against even planned spend; 90-110% is on track. KPI index uses aggregate window totals and the signed target. Q1/Q2 are on pace; Q3/Q4 are off pace.",
            "Guardrail breaches or missing measurements block scaling regardless of quadrant. CPA with fewer than five recent conversions is not scored. Verify weekly frequency separately; cumulative reach does not prove a weekly cap.",
            "CPA drivers are an arithmetic breakdown; conversions per click includes view-through conversions and is not a click-through conversion rate. Settings timing and segment differences support hypotheses, not causal claims.",
        ],
    }
