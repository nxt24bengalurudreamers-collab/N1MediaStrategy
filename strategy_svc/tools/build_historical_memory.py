"""Build the synthetic historical memory table (50 past campaigns) for the strategy service (decision D-061).

Every company, brand, id and number is fictional. The generator is seeded, so the file is the same on every run.

    .venv\\Scripts\\python.exe strategy_svc/tools/build_historical_memory.py [output.xlsx]

Default output: strategy_svc/data/historical_memory_v1.xlsx (sheet "historical_memory").
Columns and rules: doc/data/strategy_brief_refinement_v1.md section 3.2.
"""
from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "strategy_svc" / "data" / "historical_memory_v1.xlsx"
SEED = 20261211

CHANNELS = ("search", "social", "programmatic")
STAGES = ("awareness", "consideration", "conversion")
CURRENCY = {"US": "USD", "UK": "GBP", "IN": "INR", "DE": "EUR", "FR": "EUR", "JP": "JPY", "AU": "AUD",
            "CA": "CAD", "SG": "SGD", "BR": "BRL"}
# Budget scale per currency relative to USD (synthetic, rounded).
FX = {"USD": 1, "GBP": 0.8, "INR": 83, "EUR": 0.92, "JPY": 150, "AUD": 1.5, "CAD": 1.36, "SGD": 1.34, "BRL": 5}

# (domain, subdomain, company, brand, market, objective, budget in USD thousands)
CAMPAIGNS = [
    ("FMCG", "Snacks", "Northbay Foods Inc.", "Crunchline Chips", "US", "Awareness", 420),
    ("FMCG", "Snacks", "Harvest Lane Foods", "Golden Puff Popcorn", "US", "Consideration", 260),
    ("FMCG", "Snacks", "Evergreen Nutrition Co.", "NutriBite Bars", "UK", "Conversion", 150),
    ("FMCG", "Beverages", "Bluecrest Beverages", "Fizzwell Soda", "US", "Awareness", 610),
    ("FMCG", "Beverages", "Bluecrest Beverages", "Aqua Terra Water", "IN", "Awareness", 180),
    ("FMCG", "Household care", "Brightway Consumer Goods", "Sparkle Home Detergent", "IN", "Consideration", 220),
    ("FMCG", "Household care", "Brightway Consumer Goods", "PureLeaf Dishwash", "UK", "Conversion", 120),
    ("FMCG", "Packaged food", "Tuscan Table Foods", "Mama Rosa Pasta Sauce", "CA", "Awareness", 140),
    ("Beauty", "Skincare", "Orchid Labs", "Velvet Dew Serum", "UK", "Conversion", 95),
    ("Beauty", "Skincare", "Orchid Labs", "Glowfield SPF", "AU", "Consideration", 110),
    ("Beauty", "Cosmetics", "Maison Lumen Beauty", "Rouge Atelier", "FR", "Awareness", 240),
    ("Beauty", "Cosmetics", "Maison Lumen Beauty", "Inkline Mascara", "US", "Conversion", 300),
    ("Beauty", "Haircare", "Verdana Personal Care", "Silkroot Shampoo", "IN", "Consideration", 160),
    ("Beauty", "Haircare", "Verdana Personal Care", "CurlCraft Styling", "BR", "Conversion", 85),
    ("Apparel", "Running shoes", "Stridewell Athletics", "Stridewell Runner X", "US", "Awareness", 720),
    ("Apparel", "Running shoes", "Peakpace Footwear", "Peakpace Trail", "DE", "Conversion", 210),
    ("Apparel", "Sportswear", "Kinetica Sports", "Kinetica Training Wear", "UK", "Consideration", 190),
    ("Apparel", "Sportswear", "Stridewell Athletics", "Stridewell Club Kit", "BR", "Conversion", 130),
    ("Apparel", "Fashion retail", "Nord Fashion Group", "Atelier Nord", "FR", "Conversion", 260),
    ("Apparel", "Fashion retail", "Loom & Lane Retail", "Loom & Lane", "US", "Consideration", 340),
    ("Automotive", "EV", "Voltaro Motors", "Voltaro E5", "DE", "Awareness", 880),
    ("Automotive", "EV", "Zephyr Automotive", "Zephyr EV Hatch", "UK", "Consideration", 520),
    ("Automotive", "SUV", "Ridgeback Motor Co.", "Ridgeback 7", "AU", "Consideration", 460),
    ("Automotive", "Dealer network", "Ridgeback Motor Co.", "Ridgeback Service Month", "US", "Lead gen", 230),
    ("Automotive", "Dealer network", "Voltaro Motors", "Voltaro Test Drive Week", "JP", "Lead gen", 300),
    ("Financial services", "Home loans", "HearthKey Finance", "HearthKey Home Loans", "IN", "Lead gen", 170),
    ("Financial services", "Banking", "Northstar Bank", "Northstar Digital Savings", "UK", "Conversion", 280),
    ("Financial services", "Banking", "Northstar Bank", "Northstar Premier Card", "SG", "Lead gen", 200),
    ("Financial services", "Insurance", "Shieldline Insurance", "Shieldline Motor Cover", "DE", "Lead gen", 240),
    ("Financial services", "Fintech app", "PocketPay Ltd", "PocketPay", "SG", "App installs", 150),
    ("Financial services", "Fintech app", "Ledgerly Technologies", "Ledgerly Invest", "IN", "App installs", 120),
    ("Telecom", "Mobile plans", "Skylink Communications", "Skylink 5G Unlimited", "DE", "Conversion", 390),
    ("Telecom", "Mobile plans", "Orbit Telecom", "Orbit Prepaid", "BR", "Awareness", 260),
    ("Telecom", "Broadband", "Skylink Communications", "Skylink Fibre 1G", "UK", "Lead gen", 310),
    ("Telecom", "Broadband", "Orbit Telecom", "Orbit Home Fibre", "IN", "Consideration", 140),
    ("Telecom", "Telecom app", "Orbit Telecom", "Orbit Play", "IN", "App installs", 90),
    ("Retail", "Grocery retail", "FreshCart Stores", "FreshCart", "CA", "Conversion", 270),
    ("Retail", "Grocery retail", "GreenBasket Online", "GreenBasket", "UK", "App installs", 160),
    ("Retail", "Department store", "Halston & Reed Ltd", "Halston & Reed Holiday", "UK", "Conversion", 450),
    ("Retail", "Home retail", "Casa Nova Home", "Casa Nova Living", "CA", "Consideration", 180),
    ("Retail", "Outdoor retail", "Trailhead Outfitters", "Trailhead Supply Black Friday", "US", "Conversion", 380),
    ("Retail", "Outdoor retail", "Trailhead Outfitters", "Trailhead Supply Spring", "US", "Awareness", 210),
    ("Travel", "Airline", "Bluewing Airways", "Bluewing Air Summer Fares", "CA", "Conversion", 330),
    ("Travel", "Airline", "Bluewing Airways", "Bluewing Air New Routes", "AU", "Awareness", 280),
    ("Travel", "Holiday packages", "Sunvoyage Travel Group", "Sunvoyage Holidays", "DE", "Conversion", 260),
    ("Travel", "Hotels", "Harbourlight Hospitality", "Harbourlight Hotels", "SG", "Consideration", 150),
    ("Travel", "Hotels", "Wanderinn Group", "Wanderinn Boutique Stays", "FR", "Conversion", 120),
    ("Consumer electronics", "Smartphones", "Novatek Electronics", "Novaphone X12", "JP", "Awareness", 950),
    ("Consumer electronics", "Audio", "Echobeam Audio", "Echobeam Buds Pro", "US", "Conversion", 410),
    ("Consumer electronics", "Audio", "Echobeam Audio", "Echobeam Soundbar", "AU", "Consideration", 170),
]

# Base weights per objective: channel -> (awareness, consideration, conversion).
BASE = {
    "Awareness": {"search": (2, 4, 3), "social": (16, 9, 3), "programmatic": (38, 18, 7)},
    "Consideration": {"search": (3, 10, 6), "social": (10, 20, 7), "programmatic": (14, 20, 10)},
    "Conversion": {"search": (2, 8, 30), "social": (5, 10, 17), "programmatic": (5, 8, 15)},
    "Lead gen": {"search": (2, 9, 28), "social": (6, 12, 16), "programmatic": (5, 9, 13)},
    "App installs": {"search": (2, 5, 14), "social": (7, 14, 28), "programmatic": (6, 9, 15)},
}

KPIS = {
    "Awareness": [("Reach", "M", 1, True), ("vCPM", "cur", 1, False), ("Video completion rate", "%", 1, True)],
    "Consideration": [("CTR", "%", 1, True), ("CPC", "cur", 1, False), ("CPCV", "cur", 1, False)],
    "Conversion": [("CPA", "cur", 1, False), ("ROAS", "x", 1, True), ("Conversion rate", "%", 1, True)],
    "Lead gen": [("CPL", "cur", 1, False), ("Qualified leads", "n", 1, True), ("Lead-to-qualified rate", "%", 1, True)],
    "App installs": [("CPI", "cur", 1, False), ("Installs", "n", 1, True), ("Day-7 retention", "%", 1, True)],
}
KPI_TARGET_USD = {"Reach": None, "vCPM": 7.2, "Video completion rate": 74, "CTR": 0.9, "CPC": 1.1, "CPCV": 0.03,
                  "CPA": 32, "ROAS": 3.2, "Conversion rate": 2.6, "CPL": 38, "Qualified leads": None,
                  "Lead-to-qualified rate": 34, "CPI": 2.4, "Installs": None, "Day-7 retention": 28}

DOMAIN_WELL = {
    "FMCG": [
        "Snacking-moment creatives (after-school, game night) on social beat plain pack shots on CTR by about {x}% and were kept for the whole flight.",
        "Retail-media audiences from the grocery partner lifted programmatic display click-through compared with generic in-market segments.",
        "An in-store sales-lift read showed a {x}% uplift in exposed regions, which justified the programmatic video weight.",
        "Short 6-second bumpers carried the brand message at a much lower cost per completed view than 15-second spots.",
        "Weather-triggered bidding for cold drinks and snacks raised conversion rate on hot weekends without raising CPM.",
    ],
    "Beauty": [
        "Creator tutorials on social drove the best cost per add-to-cart; creator content beat studio content in every week.",
        "Shade-finder and skin-quiz landing pages lifted conversion rate by about {x}% against the product page.",
        "Search on ingredient terms (niacinamide, SPF 50, hyaluronic) had the lowest CPA of all keyword groups.",
        "Sampling offers on social consideration created a retargeting pool that converted well later in the flight.",
        "Before-and-after creatives were replaced by routine-based creatives, which passed platform policy and performed better.",
    ],
    "Apparel": [
        "Running-club and race-calendar audiences on social delivered the strongest engaged reach at a fair CPM.",
        "Dynamic product ads with size availability cut CPA by about {x}% against static catalogue ads.",
        "CTV with a QR end card added measurable site visits and lifted branded search in the same regions.",
        "Search on model names and 'best running shoes for' queries carried most of the conversions at a stable CPA.",
        "Launch-day sequencing (teaser video, then product carousel, then offer) beat running all formats at once.",
    ],
    "Automotive": [
        "Configurator starts were the best mid-funnel signal; optimising programmatic to them beat optimising to clicks.",
        "Test-drive lead forms on social had a lower CPL than site forms because they were pre-filled.",
        "CTV and online video built awareness of the model name; branded search volume rose about {x}% during the flight.",
        "Dealer-radius geo-targeting kept lead quality high; dealers accepted most leads as qualified.",
        "Range and charging explainers (EV) held attention longer than lifestyle creatives.",
    ],
    "Financial services": [
        "Search on high-intent terms (home loan rates, savings account interest) delivered most qualified leads at the best CPL.",
        "Calculator tools (EMI, savings growth) on landing pages raised lead-to-qualified rate by about {x}%.",
        "Social lead forms with two qualifying questions cut junk leads without a large rise in CPL.",
        "Programmatic retargeting of calculator users converted at a much better rate than prospecting.",
        "Trust messaging (regulated, rated, years in market) beat rate-only messaging on consideration.",
    ],
    "Telecom": [
        "Address-checker landing pages for broadband qualified users early and lifted conversion rate by about {x}%.",
        "Search on competitor and 'best 5G plan' terms was the most efficient conversion source.",
        "Short social video on price-lock and no-contract offers drove the cheapest landing-page views.",
        "Programmatic geo-targeting to newly connected postcodes drove a large share of broadband sales.",
        "App-install campaigns with deep links to plan pages lifted Day-7 retention.",
    ],
    "Retail": [
        "Shopping and performance-max style search formats carried the conversion weight with a steady ROAS.",
        "Store-locator and click-and-collect messaging lifted store visits measured by the footfall partner.",
        "Countdown creatives in the last 72 hours of the sale lifted CTR by about {x}%.",
        "First-party customer lists on social gave a lower CPA than lookalike audiences.",
        "Catalogue retargeting on programmatic recovered a meaningful share of abandoned baskets.",
    ],
    "Travel": [
        "Route-level search campaigns (city pair keywords) delivered the best ROAS of the flight.",
        "Destination video on social and CTV lifted searches for the new routes by about {x}% in the launch weeks.",
        "Dynamic fare creatives with live prices beat static creatives on CTR and conversion rate.",
        "Booking-window targeting (30 to 60 days before travel) improved conversion rate on programmatic.",
        "Retargeting of abandoned searches with the same dates converted at a high rate for low cost.",
    ],
    "Consumer electronics": [
        "Launch-week CTV and YouTube built reach fast; branded search rose by about {x}% in the first ten days.",
        "Comparison and review content on social moved users into consideration at a low CPC.",
        "Search on model and feature terms (noise cancelling, battery life) delivered most conversions.",
        "Retailer co-op programmatic with stock signals avoided spend on out-of-stock regions.",
        "Unboxing creator videos had the highest completion rate of all video assets.",
    ],
}
DOMAIN_POOR = {
    "FMCG": [
        "Search conversion spend was hard to justify for a low-ticket product; most clicks did not lead to a measurable sale.",
        "Open-exchange display delivered cheap impressions but viewability fell below the 70% guardrail in the first week.",
        "Frequency on social ran above 6 per week in small regions, and CTR fell sharply after week two.",
        "The retailer sales data arrived four weeks late, so mid-flight optimisation used proxy KPIs only.",
    ],
    "Beauty": [
        "Broad awareness video had a weak completion rate; the audience skipped generic brand films.",
        "Search on generic category terms (best moisturiser) was expensive and converted poorly.",
        "Creative fatigue appeared after ten days on social; only two variants were in rotation.",
        "Influencer codes were not tracked in the main measurement, so part of the conversion was not credited.",
    ],
    "Apparel": [
        "Generic display prospecting had low viewability and almost no assisted conversions.",
        "Size and stock gaps in two key sizes wasted spend on users who could not buy.",
        "Social conversion campaigns were launched too early, before the retargeting pool was large enough.",
        "Discount-led messaging lifted short-term sales but hurt full-price sell-through afterwards.",
    ],
    "Automotive": [
        "Lead volume was good but dealer follow-up was slow, so lead-to-sale conversion was weak.",
        "Broad social conversion optimisation found cheap but low-intent leads; quality checks came too late.",
        "Programmatic display without dealer geo-fencing spent outside the sales territories.",
        "The model-year change mid-flight forced a creative swap and a two-day pause.",
    ],
    "Financial services": [
        "Compliance review of new creatives took ten days, so the flight ran on too few variants.",
        "Broad programmatic prospecting produced many leads that failed the credit pre-check.",
        "Search CPCs rose about {x}% in the last week as competitors raised bids around a rate change.",
        "Lead forms without qualifying questions created a large volume of unusable leads.",
    ],
    "Telecom": [
        "Awareness video for price offers was not tied to an address check, so many clicks came from areas without coverage.",
        "Competitor-term search CPCs were volatile and pushed CPA above target in two weeks.",
        "Social conversion campaigns were limited by a small pixel event volume in the first week.",
        "Promotional end dates changed mid-flight and creatives were updated late.",
    ],
    "Retail": [
        "Awareness spend in the sale week was too low to build demand; search hit its impression share limit.",
        "Programmatic prospecting had high CPA and little incremental value against search.",
        "Store-visit measurement covered only half the stores, so offline value was under-reported.",
        "Promotion calendars changed late and some ads showed expired offers for a day.",
    ],
    "Travel": [
        "Broad awareness video in markets without the new route wasted about {x}% of the video budget.",
        "Fare sales by competitors raised search CPCs sharply in the second half.",
        "Hotel campaigns were not tied to availability, so spend went to sold-out dates.",
        "Attribution windows were too short for long booking cycles and under-credited upper funnel.",
    ],
    "Consumer electronics": [
        "Pre-order demand outran stock in some regions; spend continued where the product was sold out.",
        "Generic tech-audience programmatic had a high CPA and few assisted conversions.",
        "Social conversion campaigns were constrained by the retailer's limited pixel access.",
        "Review content took longer to appear than planned, so consideration ran on brand assets only.",
    ],
}
CHANNEL_WELL = [
    "Programmatic took {prog}% of budget; {prog_top} carried it and met the guardrails (viewability above 70%, IVT under 2%).",
    "Social at {social}% of budget gave the cheapest engaged reach; Reels and short video beat static formats.",
    "Search at {search}% of budget was the most efficient lower-funnel source, with conversions concentrated on brand and high-intent terms.",
    "Keeping a {cons}% consideration layer fed the retargeting pool, which later converted at about twice the prospecting rate.",
]
CHANNEL_POOR = [
    "Only {search}% went to search, and the campaign hit its search impression share limit on peak days.",
    "Social reach saturated: with {social}% of budget the frequency cap was reached early in small regions.",
    "The {conv}% conversion layer was too thin to capture the demand created by the awareness spend.",
    "Programmatic weight of {prog}% included open-exchange inventory that needed exclusion lists after week one.",
]
NEXT = [
    "Next time: move about {shift} points from {from_ch} to {to_ch} and keep the guardrails unchanged.",
    "Next time: protect the {to_ch} {to_stage} budget in the last third of the flight, when demand peaks.",
    "Next time: set the measurement plan (lift study or footfall) before launch so mid-flight decisions use real outcomes.",
    "Next time: rotate at least four creative variants per channel to avoid fatigue after the second week.",
]


def matrix_for(rng: random.Random, objective: str) -> dict:
    raw = {ch: {st: BASE[objective][ch][i] * rng.uniform(0.7, 1.35) for i, st in enumerate(STAGES)} for ch in CHANNELS}
    total = sum(v for row in raw.values() for v in row.values())
    pct = {ch: {st: round(raw[ch][st] * 100 / total) for st in STAGES} for ch in CHANNELS}
    diff = 100 - sum(v for row in pct.values() for v in row.values())
    big_ch, big_st = max(((c, s) for c in CHANNELS for s in STAGES), key=lambda cs: pct[cs[0]][cs[1]])
    pct[big_ch][big_st] += diff
    return pct


def kpi_text(rng: random.Random, objective: str, currency: str, budget: float) -> tuple[str, str, list[bool]]:
    names, parts, hits = [], [], []
    for name, unit, _, higher_better in KPIS[objective]:
        names.append(name)
        factor = rng.uniform(0.82, 1.22)
        good = factor >= 1 if higher_better else factor <= 1
        if unit == "cur":
            target = KPI_TARGET_USD[name] * FX[currency] * rng.uniform(0.85, 1.15)
            actual = target * factor
            parts.append(f"{name} {actual:,.2f} {currency} (target {target:,.2f})")
        elif unit == "%":
            target = KPI_TARGET_USD[name] * rng.uniform(0.85, 1.15)
            actual = target * factor
            parts.append(f"{name} {actual:.1f}% (target {target:.1f}%)")
        elif unit == "x":
            target = KPI_TARGET_USD[name] * rng.uniform(0.85, 1.15)
            parts.append(f"{name} {target * factor:.2f}x (target {target:.2f}x)")
        elif unit == "M":
            target = budget / FX[currency] / 1000 * rng.uniform(0.08, 0.12)
            parts.append(f"{name} {target * factor:.1f}M (target {target:.1f}M)")
        else:
            target = budget / FX[currency] / rng.uniform(30, 60)
            parts.append(f"{name} {int(target * factor):,} (target {int(target):,})")
        hits.append(good)
    return "; ".join(names), "; ".join(parts), hits


def learnings(rng: random.Random, domain: str, matrix: dict, objective: str, kpi_names: str, hits: list[bool]) -> str:
    totals = {ch: sum(matrix[ch].values()) for ch in CHANNELS}
    stages = {st: sum(matrix[ch][st] for ch in CHANNELS) for st in STAGES}
    top_prog = max(STAGES, key=lambda s: matrix["programmatic"][s])
    values = {"search": totals["search"], "social": totals["social"], "prog": totals["programmatic"],
              "cons": stages["consideration"], "conv": stages["conversion"],
              "prog_top": {"awareness": "CTV and online video", "consideration": "native and video",
                           "conversion": "retargeting display"}[top_prog]}
    from_ch = max(CHANNELS, key=lambda c: totals[c])
    to_ch = rng.choice([c for c in CHANNELS if c != from_ch])
    lines = []
    well = rng.sample(DOMAIN_WELL[domain], rng.randint(2, 3)) + rng.sample(CHANNEL_WELL, rng.randint(1, 2))
    poor = rng.sample(DOMAIN_POOR[domain], rng.randint(1, 2)) + rng.sample(CHANNEL_POOR, rng.randint(0, 1))
    kpi_list = kpi_names.split("; ")
    missed = [kpi_list[i] for i, h in enumerate(hits) if not h]
    for text in well:
        lines.append("+ " + text.format(x=rng.randint(8, 35), **values))
    if missed:
        lines.append(f"- Missed target on {', '.join(missed)}; the gap opened in the second half of the flight.")
    for text in poor:
        lines.append("- " + text.format(x=rng.randint(10, 30), **values))
    lines.append("> " + rng.choice(NEXT).format(shift=rng.randint(3, 8), from_ch=from_ch, to_ch=to_ch,
                                                to_stage=rng.choice(STAGES)))
    return "\n".join(lines[:10])


def build_rows() -> list[dict]:
    rng = random.Random(SEED)
    rows = []
    for index, (domain, sub, company, brand, market, objective, k_usd) in enumerate(CAMPAIGNS, start=1):
        currency = CURRENCY[market]
        start = date(2023, 1, 9) + timedelta(days=rng.randint(0, 1330))
        days = rng.choice([21, 28, 30, 35, 42, 45, 56, 60, 75, 90])
        end = start + timedelta(days=days - 1)
        budget = round(k_usd * 1000 * FX[currency] * rng.uniform(0.9, 1.1), -2)
        matrix = matrix_for(rng, objective)
        kpi_names, kpi_values, hits = kpi_text(rng, objective, currency, budget)
        rows.append({
            "campaign_id": f"HM-{start.year}-{index:03d}",
            "company_name": company,
            "brand_name": brand,
            "domain": domain,
            "subdomain": sub,
            "market": market,
            "objective": objective,
            "start_date": start,
            "end_date": end,
            "duration_days": days,
            "total_budget": budget,
            "currency": currency,
            "allocation_matrix_pct": json.dumps(matrix),
            "top_kpis": kpi_names,
            "kpi_results": kpi_values,
            "learnings": learnings(rng, domain, matrix, objective, kpi_names, hits),
        })
    return rows


def write(rows: list[dict], out: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "historical_memory"
    headers = list(rows[0].keys())
    ws.append(headers)
    for row in rows:
        ws.append([row[h] for h in headers])
    widths = {"campaign_id": 14, "company_name": 26, "brand_name": 28, "domain": 20, "subdomain": 18, "market": 8,
              "objective": 14, "start_date": 12, "end_date": 12, "duration_days": 9, "total_budget": 14,
              "currency": 9, "allocation_matrix_pct": 60, "top_kpis": 34, "kpi_results": 60, "learnings": 110}
    for col, name in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")
        ws.column_dimensions[cell.column_letter].width = widths.get(name, 14)
    for r in range(2, len(rows) + 2):
        for c in range(1, len(headers) + 1):
            ws.cell(row=r, column=c).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=r, column=8).number_format = ws.cell(row=r, column=9).number_format = "yyyy-mm-dd"
        ws.cell(row=r, column=11).number_format = "#,##0"
    ws.freeze_panes = "B2"
    note = wb.create_sheet("about")
    note.append(["Synthetic historical memory for the strategy service (V1). Every company, brand, id and number is fictional."])
    note.append(["allocation_matrix_pct: percent of total budget per channel (search, social, programmatic) and funnel stage (awareness, consideration, conversion); the 9 numbers add to 100."])
    note.append(["learnings: '+' went well, '-' did not go well, '>' recommendation for next time."])
    note.append([f"Generated by strategy_svc/tools/build_historical_memory.py with seed {SEED}."])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    rows = build_rows()
    assert len(rows) == 50
    for row in rows:
        m = json.loads(row["allocation_matrix_pct"])
        assert sum(v for r in m.values() for v in r.values()) == 100, row["campaign_id"]
        assert 5 <= len(row["learnings"].splitlines()) <= 10, row["campaign_id"]
    write(rows, out)
    print(f"wrote {len(rows)} campaigns to {out}")


if __name__ == "__main__":
    main()
