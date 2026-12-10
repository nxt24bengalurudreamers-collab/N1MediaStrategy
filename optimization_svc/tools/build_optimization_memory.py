"""Build the synthetic optimization memory seed (50 rows) deterministically.

    python optimization_svc/tools/build_optimization_memory.py

Writes optimization_svc/data/optimization_memory_seed_v1.csv. Every brand, company and figure is fictional. Each row
is one mid-flight optimization checkpoint of a programmatic (DV360) campaign: when the KPIs were so, for this reason,
this action was taken, and this is what happened next. The service loads the seed into the optimization_memory table
the first time the table is empty (doc/data/optimization_memory_v1.md).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "optimization_memory_seed_v1.csv"
COLUMNS = ["memory_id", "brand_name", "company_name", "domain", "subdomain", "market", "objective", "channel",
           "campaign_name", "period_start", "period_end", "flight_days", "checkpoint_day", "checkpoint_label",
           "total_budget", "currency", "spend_to_date", "pacing_pct", "kpi_snapshot", "situation", "action_taken",
           "reasoning", "outcome", "verdict_level", "source", "created_at"]

# (domain, subdomain, objective, market, currency, brand, company)
CAMPAIGNS = [
    ("FMCG", "Snacks", "Awareness", "US", "USD", "Crunchline Chips", "Northbay Foods Inc."),
    ("FMCG", "Snacks", "Awareness", "UK", "GBP", "Oatcraft Bars", "Millbrook Foods Ltd"),
    ("FMCG", "Snacks", "Awareness", "IN", "INR", "Masala Crisp", "Sunpeak Consumer Pvt Ltd"),
    ("FMCG", "Snacks", "Consideration", "US", "USD", "PopHarbor Popcorn", "Harbor Snack Co."),
    ("FMCG", "Snacks", "Awareness", "AU", "AUD", "Bushland Bites", "Wattle Foods Pty"),
    ("FMCG", "Beverages", "Awareness", "JP", "JPY", "Kiri Sparkling", "Asahina Drinks KK"),
    ("FMCG", "Beverages", "Awareness", "US", "USD", "Fizzwell Soda", "Brightspring Beverages"),
    ("FMCG", "Beverages", "Consideration", "BR", "BRL", "Guaraviva", "Bebidas Sol SA"),
    ("FMCG", "Packaged food", "Awareness", "CA", "CAD", "Maple Morning Oats", "Northfield Pantry"),
    ("FMCG", "Packaged food", "Consideration", "DE", "EUR", "Gutfeld Pasta", "Feldkorn GmbH"),
    ("Beauty", "Skincare", "Conversion", "UK", "GBP", "Dewlume Serum", "Lumen Labs Ltd"),
    ("Beauty", "Skincare", "Awareness", "FR", "EUR", "Peau Claire", "Maison Rive SA"),
    ("Beauty", "Cosmetics", "Conversion", "US", "USD", "Velvet Hue", "Hue Cosmetics Inc."),
    ("Beauty", "Cosmetics", "Awareness", "KR", "KRW", "Glowseoul", "Hanbit Beauty Co."),
    ("Beauty", "Haircare", "Consideration", "IN", "INR", "Keshvana", "Ayur Naturals Pvt Ltd"),
    ("Automotive", "EV", "Consideration", "JP", "JPY", "Kaze EV", "Hoshimoto Motors"),
    ("Automotive", "SUV", "Consideration", "FR", "EUR", "Lumiere Terra", "Lumiere Auto SA"),
    ("Automotive", "Dealer network", "Lead gen", "US", "USD", "Ridgeway Dealers", "Ridgeway Auto Group"),
    ("Automotive", "EV", "Awareness", "UK", "GBP", "Voltara", "Albion Motors plc"),
    ("Financial services", "Banking", "Lead gen", "UK", "GBP", "Kestrel Current", "Kestrel Bank plc"),
    ("Financial services", "Home loans", "Lead gen", "IN", "INR", "Griha Loans", "Saffron Finance Ltd"),
    ("Financial services", "Insurance", "Lead gen", "DE", "EUR", "Nordschild", "Nordlicht Versicherung AG"),
    ("Financial services", "Fintech app", "App installs", "SG", "SGD", "PayKoi", "Lionfish Pay Pte Ltd"),
    ("Financial services", "Banking", "Conversion", "BR", "BRL", "Banco Aurora Digital", "Banco Aurora SA"),
    ("Financial services", "Insurance", "Lead gen", "CA", "CAD", "Maplecover", "Maple Ridge Insurance"),
    ("Travel", "Airline", "Conversion", "CA", "CAD", "Gullwing Saver Fares", "Gullwing Air"),
    ("Travel", "Hotels", "Conversion", "FR", "EUR", "Lumiere Stays", "Maison Lumiere Hotels"),
    ("Travel", "Holiday packages", "Conversion", "AU", "AUD", "Reefway Escapes", "Coral Coast Travel"),
    ("Travel", "Airline", "Conversion", "DE", "EUR", "Alpenflug", "Alpenglow Travel GmbH"),
    ("Telecom", "Mobile plans", "Conversion", "DE", "EUR", "Brightwave Flex", "Brightwave Telecom AG"),
    ("Telecom", "Broadband", "Consideration", "BR", "BRL", "Rio Fibra", "Rio Vivo Telecom"),
    ("Telecom", "Telecom app", "App installs", "IN", "INR", "Pulse Recharge", "Pulse Mobile Ltd"),
    ("Telecom", "Mobile plans", "Conversion", "SG", "SGD", "Lion City 5G", "Lion City Telco"),
    ("Retail", "Grocery retail", "Conversion", "CA", "CAD", "Maple Grocers Online", "Maple Grocers Inc."),
    ("Retail", "Outdoor retail", "Conversion", "US", "USD", "Summit Trailgear", "Summit Outdoor Co"),
    ("Retail", "Fashion retail", "Conversion", "FR", "EUR", "Maison Clair Mode", "Maison Clair SA"),
    ("Retail", "Home retail", "Conversion", "CA", "CAD", "Aurora Living", "Aurora Home Furnishings"),
    ("Retail", "Department store", "Conversion", "UK", "GBP", "Thames & Co Online", "Thames and Co Ltd"),
    ("Retail", "Apparel", "Conversion", "BR", "BRL", "Pampa Run", "Pampa Sportswear SA"),
    ("Energy", "Renewables", "Video views", "BR", "BRL", "Verde Solar", "Verde Energia SA"),
    ("Energy", "Utilities", "Lead gen", "AU", "AUD", "Southern Spark Home", "Southern Spark Energy"),
    ("Entertainment", "Streaming", "Video views", "US", "USD", "Atlas Streaming Plus", "Atlas Media Inc."),
    ("Entertainment", "Streaming", "Awareness", "JP", "JPY", "Kumo Originals", "Kumo Streaming KK"),
    ("Entertainment", "Gaming", "App installs", "KR", "KRW", "Hanbit Quest", "Hanbit Games"),
    ("Consumer electronics", "Audio", "Conversion", "JP", "JPY", "Hikari Sound", "Hikari Electronics"),
    ("Consumer electronics", "Smartphones", "Consideration", "US", "USD", "Novaphone", "Nova Devices Inc."),
    ("Consumer electronics", "Audio", "Awareness", "UK", "GBP", "Echobay Buds", "Echobay Audio Ltd"),
    ("Real estate", "Residential", "Lead gen", "SG", "SGD", "Cityline Homes", "Cityline Realty"),
    ("Pet care", "Pet food", "Consideration", "AU", "AUD", "Kookaburra Kibble", "Kookaburra Pet Foods"),
    ("Pet care", "Pet food", "Awareness", "US", "USD", "Tailwag Bites", "Tailwag Pet Co."),
]

UPPER = ("Awareness", "Video views")
MID = ("Consideration",)


def archetypes(objective: str) -> list[str]:
    if objective in UPPER:
        return ["display_viewability", "ctv_underpace", "yt_cpv_high", "creative_fatigue_video", "geo_cpm_gap",
                "device_tablet_poor", "on_track_hold", "frequency_high", "overpace_early"]
    if objective in MID:
        return ["olv_cpcv_good_scale", "creative_fatigue_video", "geo_cpm_gap", "device_tablet_poor",
                "on_track_hold", "frequency_high", "display_viewability"]
    return ["cpa_high_prospecting", "tracking_break", "retarget_scale", "geo_cpa_gap", "on_track_hold",
            "creative_fatigue_display", "device_desktop_cpa"]


def scenario(kind: str, rnd: random.Random, c: dict) -> dict:
    cur = c["currency"]
    tgt = lambda base, spread=0.15: round(base * (1 + rnd.uniform(-spread, spread)), 4)
    if kind == "display_viewability":
        v = round(rnd.uniform(0.58, 0.68), 3)
        cpm = tgt(7.2)
        return dict(kpis=[{"kpi": "Viewability", "target": 0.70, "actual": v, "index": round(v / 0.70, 3), "line_type": "Display"},
                          {"kpi": "vCPM", "target": cpm, "actual": round(cpm * 0.93, 4), "index": 1.075, "line_type": "Display"}],
                    situation=(f"Prospecting display was buying cheap reach: vCPM {cpm * 0.93:.2f} {cur} was 7% better than target, "
                               f"but viewability sat at {v:.0%} against the 70% guardrail. Small banner sizes (320x50, 728x90) "
                               f"carried most of the unviewable impressions."),
                    action=("Switched on Active View targeting at 70% for the display line item, paused the 320x50 size, and moved "
                            "12% of the remaining display budget into open-web 15s video, which was viewable above 74%."),
                    reasoning=("The guardrail is a hard client rule, so efficiency gained on unviewable inventory does not count. "
                               "Raising the viewability floor raises vCPM by a few percent but removes impressions that cannot "
                               "build awareness. Video had headroom on its KPI, so the moved money kept delivery on pace. "
                               "The playbook rule is: fix guardrails before chasing efficiency."),
                    outcome=(f"Viewability rose to {min(v + 0.11, 0.81):.0%} within five days; vCPM worsened by 6% but stayed "
                             "inside target. Campaign pacing held at 99%."),
                    verdict="very_necessary")
    if kind == "ctv_underpace":
        p = round(rnd.uniform(78, 86), 1)
        return dict(kpis=[{"kpi": "Video completion rate", "target": 0.90, "actual": round(rnd.uniform(0.93, 0.96), 3),
                           "index": 1.05, "line_type": "Connected TV"}],
                    situation=(f"The connected TV programmatic-guaranteed deal paced at {p}% of even delivery: the publisher "
                               f"capped avails on weekdays. Completion rate was excellent (above 93%) but money was left unspent."),
                    action=("Kept the PG deal, added a second premium streaming deal at the same CPM floor, and allowed 10% of "
                            "the CTV budget to flow to a private auction with the same brand-safety settings."),
                    reasoning=("Under-delivery on a strong line is a supply problem, not a performance problem. Moving the "
                               "unspent money out of CTV would lose the best completion rate in the plan. Adding supply keeps "
                               "the quality and recovers pacing before the last third of the flight."),
                    outcome="CTV pacing recovered to 97% in a week; completion rate stayed at 94%.",
                    verdict="can_optimize")
    if kind == "yt_cpv_high":
        t = tgt(0.03)
        a = round(t * rnd.uniform(1.12, 1.25), 4)
        return dict(kpis=[{"kpi": "CPV", "target": t, "actual": a, "index": round(t / a, 3), "line_type": "YouTube & partners"}],
                    situation=(f"YouTube in-stream skippable CPV was {a:.4f} {cur} against a target of {t:.4f}: the 30s hero "
                               f"creative was skipped before the view point by most users. The 15s vertical cut had a 20% "
                               f"better view rate."),
                    action=("Shifted creative rotation to 70% on the 15s vertical, lowered the target CPV bid by 8%, and added "
                            "a 6s bumper line from 10% of the YouTube budget for frequency-efficient reach."),
                    reasoning=("View rate is the lever for CPV; a shorter creative that holds attention lowers the cost per view "
                               "without cutting reach. Bumpers add cheap reach for the same audience. The budget stays in "
                               "YouTube because the line still delivers the most reach per currency unit."),
                    outcome=f"CPV fell to {t * 0.97:.4f} {cur} over the next seven days; reach per day rose 9%.",
                    verdict="can_optimize")
    if kind == "creative_fatigue_video":
        drop = rnd.randint(18, 32)
        return dict(kpis=[{"kpi": "Video completion rate", "target": 0.70, "actual": round(rnd.uniform(0.62, 0.68), 3),
                           "index": 0.93, "line_type": "Video"}],
                    situation=(f"Open-web video completion rate fell {drop}% over the trailing three days while frequency per "
                               f"user passed 4 per week; the single 15s story creative had run for 14 days."),
                    action=("Added two new 15s variants and moved rotation to even, lowered the frequency cap from 5 to 3 per "
                            "week, and kept the budget flat."),
                    reasoning=("The drop is a trend in the trailing window, not a to-date problem, which points to creative "
                               "wear-out. Budget moves would not fix fatigue; fresh creative and a lower cap do. Holding budget "
                               "avoids reacting to a short dip."),
                    outcome="Completion rate recovered to 0.72 within five days of the new creatives.",
                    verdict="can_optimize")
    if kind == "geo_cpm_gap":
        return dict(kpis=[{"kpi": "CPM", "target": None, "actual": round(rnd.uniform(9, 14), 2), "index": None, "line_type": "All"}],
                    situation=("The geography pivot showed two regions with CPM 20-25% below the campaign average and the same "
                               "viewability and completion rate, while the largest region was 15% above average."),
                    action=("Applied a +15% bid adjustment to the two efficient regions and -10% to the expensive region inside "
                            "the existing line items; no budget moved between line items."),
                    reasoning=("Region weighting is a cheap lever: the quality KPIs are equal, so lower CPM buys more of the same "
                               "outcome. The change stays inside line items, which keeps the approved budget split intact."),
                    outcome="Campaign CPM improved 6% over the next ten days with no loss of completion rate.",
                    verdict="can_optimize")
    if kind == "device_tablet_poor":
        return dict(kpis=[{"kpi": "Viewability", "target": 0.70, "actual": round(rnd.uniform(0.55, 0.64), 3), "index": 0.86,
                           "line_type": "Display"}],
                    situation=("The device pivot showed tablet app inventory with viewability near 58% and CTR half of smart "
                               "phone app, while taking 14% of display spend."),
                    action="Bid tablet app down by 30% and moved the freed spend to smart phone app and desktop web.",
                    reasoning=("Tablet app inventory pulled the display line below the viewability guardrail. A bid change "
                               "rather than a full exclusion keeps some scale while the guardrail recovers."),
                    outcome="Display viewability rose 5 points; CTR rose 12%.",
                    verdict="can_optimize")
    if kind == "on_track_hold":
        return dict(kpis=[{"kpi": "Primary KPI", "target": 1.0, "actual": round(rnd.uniform(1.0, 1.08), 3), "index": 1.03,
                           "line_type": "All"}],
                    situation=("Every line item paced between 95% and 104% of even delivery and every primary KPI was at or above "
                               "target; no guardrail failed and the trailing three days matched the to-date trend."),
                    action="No budget change. Kept the plan, scheduled a creative refresh check at the next checkpoint.",
                    reasoning=("Moving money from lines that all beat target adds risk with little upside, and learning phases "
                               "reset after large changes. The playbook advises holding a working plan and reviewing at the "
                               "next checkpoint."),
                    outcome="The campaign finished at 99% of budget with every KPI on target.",
                    verdict="no_need")
    if kind == "frequency_high":
        return dict(kpis=[{"kpi": "Frequency (per week)", "target": 3, "actual": round(rnd.uniform(5.5, 8.0), 1), "index": 0.5,
                           "line_type": "Display"}],
                    situation=("Unique reach plateaued while impressions kept growing: frequency reached 6+ per week on the "
                               "in-market audience, and CTR fell 25% week on week."),
                    action=("Lowered the frequency cap from 10 to 5 per week, broadened the audience with two affinity "
                            "segments, and kept the budget flat."),
                    reasoning=("Awareness value comes from new people reached; extra exposures to the same people waste "
                               "budget. Widening the audience restores reach growth at the same spend."),
                    outcome="Weekly unique reach grew 18%; CTR returned to its week-one level.",
                    verdict="can_optimize")
    if kind == "overpace_early":
        p = round(rnd.uniform(118, 130), 1)
        return dict(kpis=[{"kpi": "Pacing", "target": 100, "actual": p, "index": None, "line_type": "Display"}],
                    situation=(f"The prospecting display line spent at {p}% of even pacing in its first week because of an ASAP "
                               f"pacing setting; at that rate it would exhaust its budget eight days early."),
                    action="Switched line pacing to Even, capped daily spend at the required daily amount, and moved 5% of its budget to video to protect late-flight reach.",
                    reasoning=("Running out early leaves the last week dark for a key audience. Even pacing is the brief rule, "
                               "and the KPI was on target, so only the delivery shape needed correcting."),
                    outcome="Pacing settled at 103% within four days; the line ran to the flight end.",
                    verdict="very_necessary")
    if kind == "olv_cpcv_good_scale":
        t = tgt(0.02)
        return dict(kpis=[{"kpi": "CPCV", "target": t, "actual": round(t * 0.88, 4), "index": 1.13, "line_type": "Video"}],
                    situation=(f"Open-web video CPCV ran 12% better than target ({t * 0.88:.4f} vs {t:.4f} {cur}) with stable "
                               f"completion rate, while YouTube CPV was 9% worse than target."),
                    action="Moved 10% of the remaining YouTube budget into open-web video and kept the YouTube line live at reduced weight.",
                    reasoning=("Shifting money toward the line with the best KPI index raises the plan's overall outcome. The "
                               "step stays at 10% so the receiving line can absorb spend without raising CPM."),
                    outcome="Blended cost per completed view fell 5% over the rest of the flight.",
                    verdict="can_optimize")
    if kind == "cpa_high_prospecting":
        t = tgt(40, 0.4)
        a = round(t * rnd.uniform(1.2, 1.45), 2)
        return dict(kpis=[{"kpi": "CPA", "target": t, "actual": a, "index": round(t / a, 3), "line_type": "Display"}],
                    situation=(f"Prospecting display CPA was {a:.2f} {cur} against a target of {t:.2f}, while the retargeting "
                               f"line converted at 30% below target cost."),
                    action="Moved 15% of the remaining prospecting budget to retargeting and narrowed prospecting to the two best in-market segments.",
                    reasoning=("The CPA gap is large and persistent over 10 days, so a measured step is justified. Retargeting "
                               "has headroom; prospecting keeps enough budget to refill the retargeting pool."),
                    outcome="Blended CPA moved to 4% above target by the end of the flight.",
                    verdict="very_necessary")
    if kind == "tracking_break":
        return dict(kpis=[{"kpi": "CPA", "target": tgt(60, 0.3), "actual": None, "index": None, "line_type": "Display"}],
                    situation=("Clicks held steady but conversions dropped to near zero for three days on every line item at "
                               "once: the Floodlight tag was removed from the confirmation page in a site release."),
                    action="No budget change. Raised a tracking ticket, annotated the days, and paused automated bidding until the tag was restored.",
                    reasoning=("A simultaneous drop on every line is a measurement failure, not a performance change. Moving "
                               "money on broken data would punish lines for a site problem."),
                    outcome="Tag restored in two days; conversion counts returned to trend.",
                    verdict="very_necessary")
    if kind == "retarget_scale":
        return dict(kpis=[{"kpi": "CPA", "target": tgt(35, 0.4), "actual": None, "index": 1.18, "line_type": "Display"}],
                    situation="Retargeting beat its CPA target by 18% but paced at 85% because the audience pool was small.",
                    action="Extended the retargeting lookback window from 14 to 30 days and added site-visitor lookalikes; budget unchanged.",
                    reasoning="Under-pacing comes from pool size, not bids; a larger pool lets the strong line spend its budget.",
                    outcome="Pacing reached 98% with CPA still 10% better than target.",
                    verdict="can_optimize")
    if kind == "geo_cpa_gap":
        return dict(kpis=[{"kpi": "CPA", "target": tgt(45, 0.4), "actual": None, "index": 0.9, "line_type": "All"}],
                    situation="Two regions had CPA 35% above the campaign average with similar CTR: their landing-page conversion rate was low.",
                    action="Bid those regions down 20% and shared the landing-page finding with the client web team.",
                    reasoning="The issue is post-click, so media can only limit exposure; the real fix sits with the site.",
                    outcome="Campaign CPA improved 7%.",
                    verdict="can_optimize")
    if kind == "creative_fatigue_display":
        return dict(kpis=[{"kpi": "CTR", "target": None, "actual": round(rnd.uniform(0.0008, 0.0012), 5), "index": None,
                           "line_type": "Display"}],
                    situation="Display CTR fell 30% in the trailing three days on the offer creative after 12 days in market.",
                    action="Rotated in two new offer creatives and paused the fatigued 300x250 variant.",
                    reasoning="A trailing drop on one creative with stable inventory signals wear-out; fresh creative is the lever.",
                    outcome="CTR returned to its first-week level.",
                    verdict="can_optimize")
    if kind == "device_desktop_cpa":
        return dict(kpis=[{"kpi": "CPA", "target": tgt(50, 0.4), "actual": None, "index": 0.88, "line_type": "Display"}],
                    situation="Desktop web CPA was 25% better than smart phone web, which took 60% of spend.",
                    action="Applied +20% desktop bid adjustment and -10% on smart phone web.",
                    reasoning="The conversion path is long-form, so desktop converts better; shifting weight follows the outcome.",
                    outcome="CPA improved 8% at the same spend.",
                    verdict="can_optimize")
    raise ValueError(kind)


def build() -> list[dict]:
    rnd = random.Random(20261211)
    rows = []
    base = dt.date(2025, 3, 1)
    for i, (domain, sub, objective, market, currency, brand, company) in enumerate(CAMPAIGNS, start=1):
        kinds = archetypes(objective)
        kind = kinds[(i * 5 + 2) % len(kinds)]
        flight = rnd.choice([28, 30, 30, 31, 42, 45])
        start = base + dt.timedelta(days=rnd.randint(0, 600))
        end = start + dt.timedelta(days=flight - 1)
        checkpoint = rnd.choice([7, 10, 15, 21]) if flight >= 28 else 7
        checkpoint = min(checkpoint, flight - 5)
        budget = round(rnd.uniform(80, 420)) * 1000
        pacing = round(rnd.uniform(92, 106), 1)
        if kind == "ctv_underpace":
            pacing = round(rnd.uniform(86, 91), 1)
        if kind == "overpace_early":
            pacing = round(rnd.uniform(108, 115), 1)
        spend = round(budget * checkpoint / flight * pacing / 100, 2)
        c = {"currency": currency}
        s = scenario(kind, rnd, c)
        rows.append({
            "memory_id": f"OM-SEED-{i:03d}", "brand_name": brand, "company_name": company, "domain": domain,
            "subdomain": sub, "market": market, "objective": objective, "channel": "programmatic",
            "campaign_name": f"{brand.replace(' ', '')[:12]}_{market}_{objective.replace(' ', '')}_{start:%b%Y}",
            "period_start": start.isoformat(), "period_end": end.isoformat(), "flight_days": flight,
            "checkpoint_day": checkpoint, "checkpoint_label": f"day {checkpoint} of {flight}",
            "total_budget": budget, "currency": currency, "spend_to_date": spend, "pacing_pct": pacing,
            "kpi_snapshot": json.dumps(s["kpis"]), "situation": s["situation"], "action_taken": s["action"],
            "reasoning": s["reasoning"], "outcome": s["outcome"], "verdict_level": s["verdict"],
            "source": "synthetic_seed", "created_at": (end + dt.timedelta(days=7)).isoformat() + "T00:00:00Z",
        })
    return rows


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(data)
    print(f"wrote {len(data)} rows to {OUT}")
