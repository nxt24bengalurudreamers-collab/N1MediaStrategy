#!/usr/bin/env python3
"""CH031 synthetic DV360-style datasets: 30 campaigns from flight start to an as-of date, 360-degree reporting.
All advertisers, IDs and figures are fictional. Column names follow DV360 report-builder / SDF conventions;
real export layouts vary by report type and account."""
import os, json, shutil
from datetime import date, timedelta
import numpy as np, pandas as pd

rng = np.random.default_rng(360)
BASE = "/home/claude/dv360"; PACK = "CH031_DV360_Synthetic_Datasets"; OUT = f"{BASE}/{PACK}"
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(f"{OUT}/_answer_key")
RT = "2026/12/08 06:00 GMT"
MK = {"US": ("USD", 1.0, 1.0, [("California", .18), ("Texas", .14), ("New York", .10), ("Florida", .10), ("Illinois", .06), ("Pennsylvania", .06), ("Other", .36)]),
      "UK": ("GBP", .79, .90, [("London", .22), ("South East", .15), ("North West", .11), ("Scotland", .08), ("West Midlands", .09), ("Yorkshire and the Humber", .08), ("Other", .27)]),
      "JP": ("JPY", 150., .85, [("Tokyo", .28), ("Osaka", .12), ("Kanagawa", .10), ("Aichi", .08), ("Fukuoka", .05), ("Hokkaido", .05), ("Other", .32)]),
      "IN": ("INR", 84., .22, [("Maharashtra", .20), ("Karnataka", .13), ("Delhi", .13), ("Tamil Nadu", .11), ("Telangana", .09), ("West Bengal", .08), ("Other", .26)]),
      "AU": ("AUD", 1.52, .85, [("New South Wales", .32), ("Victoria", .26), ("Queensland", .20), ("Western Australia", .11), ("South Australia", .07), ("Other", .04)]),
      "DE": ("EUR", .92, .80, [("Nordrhein-Westfalen", .22), ("Bayern", .16), ("Baden-Wuerttemberg", .13), ("Berlin", .07), ("Hessen", .08), ("Other", .34)]),
      "FR": ("EUR", .92, .75, [("Ile-de-France", .24), ("Auvergne-Rhone-Alpes", .12), ("Provence-Alpes-Cote d'Azur", .08), ("Nouvelle-Aquitaine", .09), ("Occitanie", .09), ("Other", .38)]),
      "SG": ("SGD", 1.34, .70, [("Central Region", .30), ("East Region", .20), ("North-East Region", .20), ("West Region", .22), ("North Region", .08)]),
      "CA": ("CAD", 1.37, .85, [("Ontario", .39), ("Quebec", .22), ("British Columbia", .14), ("Alberta", .12), ("Manitoba", .04), ("Other", .09)]),
      "BR": ("BRL", 5.4, .35, [("Sao Paulo", .30), ("Rio de Janeiro", .12), ("Minas Gerais", .10), ("Parana", .06), ("Rio Grande do Sul", .06), ("Other", .36)])}
B2B = {"Financial services", "Banking", "Insurance", "Telecom", "Real estate", "Energy", "Telecom app"}
# key: type, subtype, label, USD revenue CPM, CTR, click CVR, post-view conv/1k imps, viewability, measurable, VCR, start rate, data CPM USD, budget weight, creatives
T = {"PROS": ("Display", "Simple", "Prospecting_Display_InMarket", 4.2, .0011, .008, .020, .66, .93, None, None, .80, .25, [("300x250", "HTML5", "Hero"), ("728x90", "HTML5", "Hero"), ("320x50", "Standard", "Offer")]),
     "RTG": ("Display", "Simple", "Retargeting_Display_SiteVisitors30d", 5.6, .0032, .035, .060, .68, .93, None, None, 0, .15, [("300x250", "HTML5", "Reminder"), ("300x600", "HTML5", "Offer")]),
     "NAT": ("Display", "Simple", "Contextual_Native", 6.0, .0028, .010, .015, .72, .92, None, None, .35, .20, [("1200x627", "Native", "Article"), ("1200x627", "Native", "Product")]),
     "PMP": ("Display", "Simple", "PMP_PremiumPublishers_Display", 8.5, .0016, .009, .022, .78, .95, None, None, 0, .15, [("970x250", "HTML5", "Hero"), ("300x600", "HTML5", "Hero")]),
     "OLV": ("Video", "Simple", "OpenWeb_OLV_15s", 12.5, .0018, .006, .025, .74, .95, .72, .98, .80, .22, [("1920x1080", "Video", "15sStory")]),
     "YT": ("YouTube & partners", "Video action", "YouTube_InStream_Skippable", 9.0, .0030, .009, .020, .90, .98, .31, .97, 0, .22, [("1920x1080", "Video", "30sHero"), ("1080x1920", "Video", "15sVertical")]),
     "CTV": ("Connected TV", "Simple", "CTV_Premium_PG", 30.0, 0, 0, .10, .96, .62, .95, .99, 1.10, .30, [("1920x1080", "Video", "30sTV")]),
     "APP": ("Display", "App install", "AppInstall_Interstitial", 7.5, .0085, .10, 0, .70, .90, None, None, .40, .40, [("320x480", "HTML5", "Install"), ("300x250", "HTML5", "Install")])}
OBJ = {"Awareness": [("UF", "UpperFunnelReach", ["CTV", "OLV"]), ("RX", "ReachExtension", ["YT", "PROS"])],
       "Video views": [("VV", "VideoViews", ["YT", "OLV"]), ("CT", "ConnectedTV", ["CTV"])],
       "Consideration": [("CN", "Consideration", ["NAT", "PROS"]), ("VD", "VideoSupport", ["YT", "OLV"])],
       "Conversion": [("PR", "Prospecting", ["PROS", "PMP"]), ("PF", "Performance", ["RTG", "OLV"])],
       "Lead gen": [("PR", "Prospecting", ["PROS", "NAT"]), ("PF", "Performance", ["RTG"])],
       "App installs": [("AI", "AppInstalls", ["APP", "PROS"]), ("VD", "VideoSupport", ["YT"])]}
CONV_OBJ = {"Conversion", "Lead gen", "App installs"}
PREF = {"S03": ["NAT", "PROS", "APP"], "S04": ["PROS", "NAT"], "S06": ["PROS", "NAT", "APP"], "S07": ["PMP", "CTV"], "S08": ["RTG"],
        "S09": ["PROS", "CTV", "OLV", "YT"], "S10": ["PROS", "NAT"], "S11": ["APP", "PROS"], "S13": ["APP", "PROS"]}
SPECS = [(1, "Northwind Snacks", "NWS", "FMCG", "US", "Awareness", "S01", "11-24", "launch", 30, 0),
         (2, "Lumora Skincare", "LUM", "Beauty", "UK", "Conversion", "S02", "11-29", "mid", 30, 5),
         (3, "Kaito Motors", "KTM", "Automotive", "JP", "Consideration", "S03", "11-26", "mid", 31, 1),
         (4, "Saffron Home Loans", "SHL", "Financial services", "IN", "Lead gen", "S06", "11-20", "launch", 30, 1),
         (5, "Coral Coast Travel", "CCT", "Travel", "AU", "Conversion", "S09", "12-06", "landing", 30, 4),
         (6, "Brightwave Telecom", "BWT", "Telecom", "DE", "Conversion", "S05", "11-27", "mid", 30, 6),
         (7, "Maison Clair", "MCL", "Fashion retail", "FR", "Conversion", "S04", "11-25", "mid", 30, 5),
         (8, "Lionfish Pay", "LFP", "Fintech app", "SG", "App installs", "S11", "11-22", "launch", 28, 4),
         (9, "Maple Grocers", "MPG", "Grocery retail", "CA", "Conversion", "S07", "12-05", "landing", 31, 1),
         (10, "Verde Energia", "VDE", "Energy", "BR", "Video views", "S01", "11-23", "mid", 30, 0),
         (11, "Summit Outdoor Co", "SOC", "Outdoor retail", "US", "Conversion", "S08", "11-30", "mid", 30, 4),
         (12, "Kestrel Bank", "KBK", "Banking", "UK", "Lead gen", "S10", "11-28", "mid", 30, 5),
         (13, "Sakura Beverages", "SKB", "Beverages", "JP", "Awareness", "S02", "12-04", "landing", 30, 4),
         (14, "Pulse Mobile", "PMB", "Telecom app", "IN", "App installs", "S13", "11-21", "launch", 30, 6),
         (15, "Kookaburra Pet Foods", "KPF", "Pet care", "AU", "Consideration", "S03", "11-29", "mid", 30, 1),
         (16, "Nordlicht Versicherung", "NLV", "Insurance", "DE", "Lead gen", "S06", "11-26", "mid", 30, 4),
         (17, "Belle Rive Cosmetics", "BRC", "Beauty", "FR", "Awareness", "S09", "11-24", "mid", 30, 5),
         (18, "Merlion Eats", "MLE", "Food delivery app", "SG", "App installs", "S05", "11-27", "mid", 30, 4),
         (19, "Aurora Home Furnishings", "AHF", "Home retail", "CA", "Conversion", "S13", "11-30", "mid", 30, 5),
         (20, "Rio Vivo Telecom", "RVT", "Telecom", "BR", "Consideration", "S04", "11-22", "mid", 30, 4),
         (21, "Atlas Streaming Plus", "ATS", "Entertainment", "US", "Video views", "S07", "11-25", "mid", 30, 1),
         (22, "Thames and Co", "TCO", "Department store", "UK", "Conversion", "S11", "12-01", "landing", 30, 5),
         (23, "Hikari Electronics", "HKE", "Consumer electronics", "JP", "Conversion", "S08", "12-07", "landing", 30, 3),
         (24, "Ganga Fresh", "GGF", "FMCG", "IN", "Awareness", "S01", "12-03", "landing", 30, 0),
         (25, "Southern Spark Energy", "SSE", "Energy", "AU", "Lead gen", "S10", "11-19", "launch", 30, 4),
         (26, "Alpenglow Travel", "AGT", "Travel", "DE", "Conversion", "S02", "11-29", "mid", 30, 4),
         (27, "Lumiere Auto", "LMA", "Automotive", "FR", "Consideration", "S03", "12-06", "landing", 30, 1),
         (28, "Pampa Sportswear", "PSW", "Apparel", "BR", "Conversion", "S05", "12-02", "landing", 30, 5),
         (29, "Cityline Realty", "CLR", "Real estate", "SG", "Lead gen", "S06", "12-05", "landing", 31, 1),
         (30, "Gullwing Air", "GWA", "Airline", "CA", "Conversion", "S09", "11-18", "launch", 30, 3)]
LQ = {"quality": dict(cpm=.55, view=.40, ctr=.6, cvr=.45, pv=.3, ivt=.06, unsafe=.014), "fraud": dict(cpm=.5, view=.33, ctr=3.6, cvr=.03, pv=.05, ivt=.24, unsafe=.006)}
EXCH = [("Google Ad Manager", 1, .34, 1.0, 1.05), ("Magnite DV+", 2, .16, .98, 1.0), ("PubMatic", 3, .14, .95, .95), ("Index Exchange", 4, .14, 1.02, 1.0),
        ("OpenX", 5, .10, .92, .90), ("TripleLift", 6, .06, 1.05, 1.10), ("Sharethrough", 7, .06, 1.0, 1.05)]
CTV_EX = [("Magnite Streaming", 11, .45, 1, 1), ("FreeWheel", 12, .35, 1, 1.03), ("Google Ad Manager", 1, .20, 1, .97)]
YT_EX = [("YouTube", 21, .88, 1, 1), ("Google video partners", 22, .12, .9, .8)]
DEV = {"display": [("Smart Phone", "App", .38, 1.35, .7, .95, .9), ("Smart Phone", "Web", .27, 1.1, .9, 1, .95), ("Desktop", "Web", .27, .8, 1.3, 1.08, 1.1), ("Tablet", "App", .05, 1, .9, 1, .95), ("Tablet", "Web", .03, 1, 1, 1, 1)],
       "video": [("Smart Phone", "App", .32, 1.2, .8, .95, .92), ("Smart Phone", "Web", .20, 1.05, .9, 1, .95), ("Desktop", "Web", .36, .85, 1.25, 1.06, 1.08), ("Tablet", "App", .07, 1, .95, 1, .97), ("Tablet", "Web", .05, 1, 1, 1, 1)],
       "yt": [("Smart Phone", "App", .55, 1.1, .9, 1, .95), ("Desktop", "Web", .22, .9, 1.2, 1, 1.05), ("Connected TV", "App", .17, .1, .3, 1, 1.15), ("Tablet", "App", .06, 1, 1, 1, 1)],
       "ctv": [("Connected TV", "App", 1.0, 1, 1, 1, 1)]}
AGES = ["18-24", "25-34", "35-44", "45-54", "55-64", "65+", "Unknown"]; AGE_W = [.12, .24, .22, .17, .12, .07, .06]
AGE_CTR = [1.25, 1.1, 1.0, .92, .85, .8, 1]; AGE_CVR = [.7, 1.0, 1.15, 1.15, 1.0, .85, .9]
GEND = {"Beauty": [.70, .22, .08], "Automotive": [.32, .60, .08]}
HOURS = np.array([.6, .4, .3, .25, .3, .5, 1, 1.6, 2, 2.1, 2.2, 2.4, 2.7, 2.6, 2.3, 2.2, 2.3, 2.6, 3, 3.3, 3.4, 3.1, 2.2, 1.2])
DOWF = [1.0, 1.02, 1.02, 1.0, .98, .93, .95]
ACTS = {"Conversion": [("Purchase", 1, True), ("Add to Cart", 3.0, False), ("Product Page View", 9.0, False)],
        "Lead gen": [("Lead Form Submit", 1, True), ("Quote Start", 2.6, False), ("Landing Page Visit", 14.0, False)],
        "App installs": [("App Install (MMP postback)", 1, True), ("Registration Complete", .38, False)],
        "other": [("Landing Page Visit", 1, True), ("Store Locator Click", .18, False)]}
SC = {"S01": ("Healthy control", "No injected issue; normal noise and weekday patterns", "Q1 throughout", "Protect and scale gradually; no corrective action", "All reports within normal ranges"),
      "S02": ("Auction / CPM inflation", "CPMs ramp up to +34% from day {e} on every line item (seasonal auction pressure); CTR and CVR unchanged", "Q2 from about day {e2}", "Decompose CPA: it is CPM-driven. Shift budget to the most efficient lines and inventory, review bid caps; treat as temporary if seasonal", "01 Standard (CPM = Revenue / Impressions rises on all lines; CTR and CVR flat)"),
      "S03": ("Creative fatigue", "Lead creative CTR decays about 10% a day on the target line; frequency builds about twice as fast", "Q2 from about day 6", "Rotate in fresh creative, reduce weight on the tired asset, tighten frequency", "02 Creative (lead creative CTR falls), 09 Reach (frequency climbs)"),
      "S04": ("Inventory quality drift", "From day {e} viewability targeting is removed and all exchanges enabled: 46% of the target line's impressions move to a long-tail exchange (BlueReef Exchange, fictional) with 40% viewability, low CTR/CVR and 6% IVT", "Q2 on CPA lines; on CPC lines the KPI can look fine (cheap, low-quality clicks) while viewability and IVT guardrails breach, so treat it as Q2", "Block the exchange and app inventory, restore 70% viewability targeting, review automated bidding", "03 Exchange (BlueReef share, low viewability), 04 Device (Smart Phone / App spike), 11 Verification (IVT), 12 Change history"),
      "S05": ("Floodlight tracking break", "The main Floodlight activity under-reports on days {e} to {e1} (about 4% of normal) and partly on day {e2}; impressions, clicks and secondary activities stay normal", "Looks like Q2; the truth is a data-quality problem", "Flag the days, fix the tag, exclude them from KPI trends; do not optimise on them", "10 Floodlight (main activity collapses, secondary activities normal), 01 Standard (clicks normal)"),
      "S06": ("Narrow targeting / low bid", "The target line delivers about 60% of plan after audience and geo narrowing; CVR is about 15% better", "Q3", "Unlock delivery: broaden audience or geo, raise the bid in steps; reallocate if it still cannot spend", "01 Standard (spend below plan vs the brief budget), 12 Change history (targeting narrowed), KPI better than target"),
      "S07": ("Deal / PMP under-delivery", "The deal-only line delivers about 40% of plan; performance is on target", "Q3", "Check deal ID, floor and publisher availability; add backup open-auction or alternative deals; reallocate", "01 Standard (low spend), 03 Exchange / Inventory source (deal volume low), 12 Change history (deals only)"),
      "S08": ("Frequency cap too tight", "The retargeting weekly cap is cut to 2 on day {e}: delivery falls to about 57% of plan, CVR about 10% better", "Q3 from day {e}", "Relax the cap within brief limits, extend the retargeting window, or reallocate", "01 Standard (low spend), 09 Reach (frequency stops growing), 12 Change history (cap cut)"),
      "S09": ("Over-pacing after pacing/bid change", "Pacing switched to ASAP and bid raised on day {e}: delivery about 160% of plan, CPM +20%, CTR -16%, CVR -14%, frequency up; the line can run out of budget", "Off-pace (over) with falling performance", "Re-pace: even pacing, daily cap, lower bid; then fix performance", "01 Standard (spend well above plan, possible budget exhaustion), 09 Reach (frequency up), 12 Change history (ASAP, bid up)"),
      "S10": ("Wrong audience list", "A stale CRM audience list replaces the site-visitor list on day {e}: delivery about 55%, CTR -22%, CVR -67%", "Q4 from day {e}", "Restore the correct audience and check setup; reallocate budget until fixed", "01 Standard (low spend, CVR collapse), 12 Change history (audience replaced)"),
      "S11": ("IVT / fraud spike", "A newly enabled long-tail exchange (BlueReef Exchange, fictional) takes 38% of impressions from day {e}: CTR 3.6x, near-zero conversions, IVT 24%", "Pacing over or on track with collapsing performance and an IVT breach", "Block the exchange, request IVT credits, tighten verification and pre-bid filters", "03 Exchange (BlueReef: high CTR, almost no conversions), 11 Verification (IVT spike), 12 Change history (exchange enabled)"),
      "S13": ("Recovery after optimisation", "The target line under-delivers with weak CTR/CVR until day {e}, when the bid rises 35% and a new creative goes live; delivery then catches up (about 130%) and the KPI beats target", "Q4 until day {e}, Q3 while delivery catches up, then Q1", "Confirm 3+ days of sustained improvement before scaling; set the required daily spend to land the budget", "01 Standard (pacing and KPI recover after day {e}), 02 Creative (v2 creative), 12 Change history (bid + creative)")}


def noise(s): return float(np.exp(rng.normal(-s * s / 2, s)))
def jitter(w, s=.08): w = np.asarray(w, float); return w * np.exp(rng.normal(0, s, len(w)))
def lr_alloc(total, w):
    w = np.asarray(w, float); total = int(total)
    if total <= 0 or w.sum() <= 0: return np.zeros(len(w), dtype=int)
    q = total * w / w.sum(); b = np.floor(q).astype(int); r = total - int(b.sum())
    if r > 0: b[np.argsort(-(q - b))[:r]] += 1
    return b
def money_alloc(total, w):
    w = np.asarray(w, float)
    if len(w) == 0: return np.zeros(0)
    if abs(total) < 1e-9 or w.sum() <= 0: return np.zeros(len(w))
    v = np.round(total * w / w.sum(), 2); v[int(np.argmax(w))] += round(total - v.sum(), 2); return np.round(v, 2)
def cap_fix(v, cap):
    v = np.asarray(v, int).copy(); cap = np.asarray(cap, int); ex = int(np.maximum(v - cap, 0).sum()); v = np.minimum(v, cap)
    for i in np.argsort(-(cap - v)):
        if ex <= 0: break
        t = min(ex, int(cap[i] - v[i])); v[i] += t; ex -= t
    return v
def sig(x): return float(f"{x:.3g}")
def pct(a, b): return f"{a / b * 100:.2f}%" if b else "0.00%"

MONEY = ["media", "pf", "data", "ver", "tmc", "rev"]
NAME = {"imps": "Impressions", "clicks": "Clicks", "pc": "Post-Click Conversions", "pv": "Post-View Conversions", "meas": "Active View: Measurable Impressions",
        "view": "Active View: Viewable Impressions", "st": "Starts (Video)", "q1": "First-Quartile Views (Video)", "mid": "Midpoint Views (Video)",
        "q3": "Third-Quartile Views (Video)", "comp": "Complete Views (Video)", "media": "Media Cost (Advertiser Currency)", "pf": "Platform Fee (Adv Currency)",
        "data": "Data Fees (Adv Currency)", "ver": "CPM Fee 1 (Adv Currency)", "tmc": "Total Media Cost (Advertiser Currency)", "rev": "Revenue (Adv Currency)"}


def split(tot, w, ctr=None, cvr=None, view=None, cpm=None):
    n = len(w); one = np.ones(n)
    ctr, cvr, view, cpm = [one if a is None else np.asarray(a, float) for a in (ctr, cvr, view, cpm)]
    o = {"imps": lr_alloc(tot["imps"], jitter(w))}
    o["clicks"] = lr_alloc(tot["clicks"], o["imps"] * ctr + 1e-9)
    o["pc"] = lr_alloc(tot["pc"], o["clicks"] * cvr + 1e-9)
    o["pv"] = lr_alloc(tot["pv"], o["imps"] + 1e-9)
    o["meas"] = cap_fix(lr_alloc(tot["meas"], o["imps"] + 1e-9), o["imps"])
    o["view"] = cap_fix(lr_alloc(tot["view"], o["meas"] * view + 1e-9), o["meas"])
    if tot.get("video"):
        o["st"] = cap_fix(lr_alloc(tot["st"], o["imps"] + 1e-9), o["imps"]); prev = o["st"]
        for c in ("q1", "mid", "q3", "comp"): o[c] = cap_fix(lr_alloc(tot[c], prev + 1e-9), prev); prev = o[c]
    for c in MONEY: o[c] = money_alloc(tot[c], o["imps"] * cpm + 1e-9)
    return [{c: (o[c][i] if c in o else None) for c in list(NAME)} | {"video": tot.get("video")} for i in range(n)]


def metrics(d, cols):
    o = {}
    for c in cols:
        if c == "ctr": o["Click Rate (CTR)"] = pct(d["clicks"], d["imps"])
        elif c == "tconv": o["Total Conversions"] = int(d["pc"] + d["pv"])
        elif c == "pview": o["Active View: % Viewable Impressions"] = pct(d["view"], d["meas"])
        elif c == "pmeas": o["Active View: % Measurable Impressions"] = pct(d["meas"], d["imps"])
        elif c == "vcr": o["Completion Rate (Video)"] = pct(d["comp"], d["st"]) if d.get("video") else ""
        else:
            v = d.get(c); o[NAME[c]] = "" if v is None else (round(float(v), 2) if c in MONEY else int(v))
    return o


def write_dv(path, rows, dims, drange, adv_id, footer=True, total=True):
    df = pd.DataFrame(rows)
    with open(path, "w", newline="", encoding="utf-8") as f:
        df.to_csv(f, index=False)
        if not footer: return
        if total:
            tot = {c: "" for c in df.columns}
            for c in df.columns:
                if c in dims or df[c].astype(str).str.endswith("%").any(): continue
                col = pd.to_numeric(df[c], errors="coerce").dropna()
                if len(col): tot[c] = round(float(col.sum()), 2) if (col % 1 != 0).any() else int(col.sum())
            g = lambda c: float(tot[c]) if tot.get(c, "") != "" else 0.0
            for rc, (a, b) in {"Click Rate (CTR)": ("Clicks", "Impressions"), "Active View: % Viewable Impressions": ("Active View: Viewable Impressions", "Active View: Measurable Impressions"),
                               "Active View: % Measurable Impressions": ("Active View: Measurable Impressions", "Impressions"), "Completion Rate (Video)": ("Complete Views (Video)", "Starts (Video)")}.items():
                if rc in tot: tot[rc] = pct(g(a), g(b))
            pd.DataFrame([tot]).to_csv(f, index=False, header=False)
        f.write(f"\nReport Time:,{RT}\nDate Range:,{drange}\nGroup By:,{','.join(dims)}\n")
        f.write('MRC Accredited Metrics,"Active View metrics are accredited only when Measurement Source = Measured or Measured & Modeled; Unique Reach metrics are not MRC accredited"\n')
        f.write(f"Filter by Advertiser ID:,{adv_id}\n")


def kpi_for(obj, tk):
    if tk == "CTV": return "Video completion rate", "higher"
    if tk == "OLV": return "CPCV", "lower"
    if tk == "YT": return ("CPCV", "lower") if obj in ("Conversion", "Lead gen") else ("CPV", "lower")
    if obj in CONV_OBJ: return "CPA", "lower"
    if obj == "Consideration": return "CPC", "lower"
    return "vCPM", "lower"


def expected_kpi(kpi, cpm, t, obj):
    ctr, cvr, pv = t[4], (t[5] if obj in CONV_OBJ else .45), (t[6] if obj in CONV_OBJ else 0)
    if kpi == "CPA": return cpm / (1000 * (ctr * cvr + pv / 1000))
    if kpi == "CPC": return cpm / (1000 * ctr)
    if kpi == "vCPM": return cpm / (t[7] * t[8])
    if kpi in ("CPCV", "CPV"): return cpm / 1000 / (t[10] * t[9])
    return t[9]


def kpi_val(kpi, s):
    if kpi == "CPA": return s["rev"] / s["conv"] if s["conv"] else None
    if kpi == "CPC": return s["rev"] / s["clicks"] if s["clicks"] else None
    if kpi == "vCPM": return s["rev"] / s["view"] * 1000 if s["view"] else None
    if kpi in ("CPCV", "CPV"): return s["rev"] / s["comp"] if s["comp"] else None
    return s["comp"] / s["st"] if s["st"] else None


def effects(sc, k, e, tgt):
    m = dict(pace=1., cpm=1., ctr=1., cvr=1., pv=1., view=1., ivt=.008, unsafe=.003, track=1., lowq=0., lowq_kind=None, fgrow=1.)
    aft = e > 0 and k >= e
    if sc == "S02":
        m["cpm"] = 1 + .34 * (0 if k < e else min(1., (k - e + 1) / 3))
    elif sc == "S05":
        m["track"] = .04 if e <= k <= e + 1 else (.55 if k == e + 2 else 1.)
    elif tgt:
        if sc == "S03": m["fgrow"] = 1.9
        elif sc == "S04" and aft: m.update(lowq=.46, lowq_kind="quality")
        elif sc == "S06" and aft: m.update(pace=.60, cvr=1.15, pv=1.15, cpm=1.03)
        elif sc == "S07" and aft: m.update(pace=.40, cvr=1.06, pv=1.06, unsafe=.0005)
        elif sc == "S08" and aft: m.update(pace=.57, cvr=1.10, pv=1.10, fgrow=.15)
        elif sc == "S09" and aft: m.update(pace=1.6, cpm=1.20, ctr=.84, cvr=.86, fgrow=2.6)
        elif sc == "S10" and aft: m.update(pace=.55, cvr=.33, ctr=.78)
        elif sc == "S11" and aft: m.update(lowq=.38, lowq_kind="fraud", pace=1.2)
        elif sc == "S13": m.update(pace=.58, ctr=.72, cvr=.62) if k < e else m.update(pace=1.32, ctr=1.05, cvr=1.08)
    return m


def c_mult(li, c, k):
    if li.get("fatigue") and c is li["creatives"][0]: return 1.2 * .90 ** max(0, k - 1)
    return 1.3 if c["start"] > 1 else 1.0


def sim_day(li, k, m, R, ctr_dow, obj, kw=None):
    kw = k if kw is None else kw
    t = li["t"]; segs = [("normal", 1 - m["lowq"])] + ([("lowq", m["lowq"])] if m["lowq"] > 0 else [])
    cvr0 = 0.0 if li["tk"] == "CTV" else (t[5] if obj in CONV_OBJ else .45); pv0 = t[6] if obj in CONV_OBJ else 0.0
    r = {"normal": dict(cpm=li["cpm_local"] * m["cpm"] * noise(.04), ctr=t[4] * m["ctr"] * ctr_dow * noise(.05), cvr=cvr0 * m["cvr"], pv=pv0 * m["pv"],
                        view=min(.99, t[7] * m["view"] * noise(.02)), meas=t[8], ivt=m["ivt"], unsafe=m["unsafe"])}
    if m["lowq"] > 0:
        q, n0 = LQ[m["lowq_kind"]], r["normal"]
        r["lowq"] = dict(cpm=n0["cpm"] * q["cpm"], ctr=n0["ctr"] * q["ctr"], cvr=n0["cvr"] * q["cvr"], pv=n0["pv"] * q["pv"], view=q["view"], meas=t[8], ivt=q["ivt"], unsafe=q["unsafe"])
    if R <= 0: return []
    imps = int(round(R * 1000 / sum(sh * r[s]["cpm"] for s, sh in segs)))
    crs = [c for c in li["creatives"] if c["start"] <= k]; atoms = []
    for (s, _), si in zip(segs, lr_alloc(imps, [sh for _, sh in segs])):
        rr = r[s]
        for c, im in zip(crs, lr_alloc(si, jitter([c["w"] for c in crs], .05))):
            im = int(im); clicks = int(rng.poisson(im * rr["ctr"] * c_mult(li, c, kw))) if rr["ctr"] > 0 else 0
            pc = int(rng.poisson(clicks * rr["cvr"] * m["track"])); pv = int(rng.poisson(im / 1000 * rr["pv"] * m["track"]))
            pc_true = int(rng.poisson(clicks * rr["cvr"])) if m["track"] < 1 else pc
            meas = int(rng.binomial(im, rr["meas"])); vw = int(rng.binomial(meas, rr["view"]))
            a = dict(seg=s, cr=c, imps=im, clicks=clicks, pc=pc, pv=pv, pc_true=pc_true, meas=meas, view=vw, wrev=im * rr["cpm"], ivt=rr["ivt"], unsafe=rr["unsafe"],
                     st=None, q1=None, mid=None, q3=None, comp=None)
            if t[9] is not None:
                st = int(rng.binomial(im, t[10])); comp = int(rng.binomial(st, min(.99, t[9] * noise(.03))))
                q3 = comp + int(rng.binomial(st - comp, .35)); mid = q3 + int(rng.binomial(st - q3, .4)); q1 = mid + int(rng.binomial(st - mid, .5))
                a.update(st=st, q1=q1, mid=mid, q3=q3, comp=comp)
            atoms.append(a)
    return atoms


def totals(atoms, video):
    d = {c: int(sum(a[c] for a in atoms)) for c in ("imps", "clicks", "pc", "pv", "meas", "view", "pc_true")}
    for c in ("st", "q1", "mid", "q3", "comp"): d[c] = int(sum(a[c] for a in atoms)) if video else None
    d["video"] = video; return d


from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from datetime import datetime
def _sheet(ws, headers, rows, widths):
    ws.append(headers)
    for c in ws[1]: c.font = Font(name="Arial", bold=True, color="1F3A4D"); c.fill = PatternFill("solid", fgColor="E3EEF3"); c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows: ws.append(list(r))
    for row in ws.iter_rows(min_row=2):
        for c in row: c.font = Font(name="Arial"); c.alignment = Alignment(vertical="top", wrap_text=True, horizontal="left")
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
def write_io_xlsx(b, path, cur):
    D = lambda s: datetime.strptime(s, "%Y-%m-%d"); c = b["campaign"]; dw = b["data_window"]; pr = b["performance_rule"]
    wb = Workbook(); ws = wb.active; ws.title = "IO Summary"
    rows = [("Document", b["document"]), ("Dataset ID", b["dataset_id"]), ("Advertiser", b["advertiser"]), ("Advertiser ID", b["advertiser_id"]), ("Vertical", b["vertical"]),
            ("Market", b["market"]), ("Currency", b["currency"]), ("Campaign", c["name"]), ("Campaign ID", c["id"]), ("Objective", c["objective"]),
            ("Flight start", D(c["flight_start"])), ("Flight end", D(c["flight_end"])), ("Flight days", c["flight_days"]), (f"Total budget ({cur})", b["budget"]["total"]),
            ("Budget basis", b["budget"]["basis"]), ("Data available from", D(dw["start"])), ("As-of date (data available to)", D(dw["end"])), ("Flight days elapsed at as-of date", dw["flight_days_elapsed"]),
            ("Stage at as-of date", dw["stage_at_as_of_date"]), ("Conversion counting", b["conversion_counting"]), ("Pacing rule", b["pacing_rule"]["method"]), ("On-track pacing band", "90% to 110% of expected spend to date"),
            ("Performance rule", f"KPI index over the {pr['window']}: {pr['index']}"), ("Good performance if KPI index is at least", pr["good_if_index_at_least"]),
            ("Note", "Synthetic data: every advertiser, ID and figure is fictional. Budgets and KPI targets are the signed IO values for this exercise.")]
    _sheet(ws, ["Field", "Value"], rows, [38, 100])
    for r in range(2, len(rows) + 2):
        v = ws.cell(r, 2)
        if isinstance(v.value, datetime): v.number_format = "yyyy-mm-dd"
        if ws.cell(r, 1).value.startswith("Total budget"): v.number_format = "#,##0.00"
    ws2 = wb.create_sheet("Insertion Orders")
    _sheet(ws2, ["IO ID", "Insertion Order", f"Budget ({cur})", "Pacing"], [(i["io_id"], i["name"], i["budget"], i["pacing"]) for i in b["budget"]["insertion_orders"]], [14, 50, 18, 12])
    for r in range(2, ws2.max_row + 1): ws2.cell(r, 3).number_format = "#,##0.00"
    ws3 = wb.create_sheet("Line Items"); lis = b["line_items"]
    _sheet(ws3, ["Line Item ID", "Line Item", "IO ID", "Type", f"Budget ({cur})", "KPI", "KPI target", "KPI direction", "Frequency cap (per week)"],
           [(l["line_item_id"], l["name"], l["io_id"], l["type"], l["budget"], l["kpi"]["type"], l["kpi"]["target"], l["kpi"]["direction"], l["frequency_cap_per_week"]) for l in lis], [14, 46, 12, 20, 16, 22, 12, 18, 14])
    for r, l in enumerate(lis, 2): ws3.cell(r, 5).number_format = "#,##0.00"; ws3.cell(r, 7).number_format = "0.0%" if l["kpi"]["type"] == "Video completion rate" else "#,##0.00"
    ws4 = wb.create_sheet("Guardrails"); g = b["guardrails"]
    _sheet(ws4, ["Guardrail", "Threshold", "Applies to"], [("Viewability (minimum)", g["viewability_min_pct"] / 100, g["viewability_applies_to"]),
           ("Invalid traffic, IVT (maximum)", g["ivt_max_pct"] / 100, "All line items"), ("Brand-unsafe impressions (maximum)", g["brand_unsafe_max_pct"] / 100, "All line items")], [36, 12, 60])
    for r in range(2, 5): ws4.cell(r, 2).number_format = "0.0%"
    wb.save(path)


manifest, keys, truth, example = [], [], [], {}
for (num, adv, code, vert, mk, obj, sc, wend, pos, F, e) in SPECS:
    cur, fx, costf, regs = MK[mk]; ds = f"DS{num:02d}"
    folder = f"{ds}_{adv.replace(' ', '')}_{mk}_{obj.replace(' ', '')}"; dout = f"{OUT}/{folder}"; os.makedirs(dout)
    wE = date(2026, int(wend[:2]), int(wend[3:])); wS = wE - timedelta(days=9)
    fS = wS if pos == "launch" else (wS - timedelta(days=10) if pos == "mid" else wE - timedelta(days=F - 1)); fE = fS + timedelta(days=F - 1)
    pre_days = (wS - fS).days; days = [fS + timedelta(days=i) for i in range(pre_days + 10)]; drange = f"{fS:%Y/%m/%d} to {wE:%Y/%m/%d}"
    adv_id = int(rng.integers(3_000_000, 9_999_999)); camp_id = int(rng.integers(20_000_000, 69_999_999))
    camp = f"{code}_{mk}_{obj.replace(' ', '')}_{fS:%b%Y}"; b2b = vert in B2B
    dsx = dict(fx=fx, costf=costf, pf=round(float(rng.uniform(.08, .12)), 3), markup=round(float(rng.uniform(.08, .15)), 3))
    total_budget = rng.uniform(90_000, 320_000) * max(costf, .3) * fx
    ios, lis = [], []
    for tag, label, tks in OBJ[obj]:
        io = dict(id=int(rng.integers(10_000_000, 99_999_999)), name=f"{code}_{mk}_{tag}_{label}_{fS:%b%y}", lis=[]); ios.append(io)
        for tk in tks:
            t = T[tk]; kpi, direc = kpi_for(obj, tk)
            li = dict(id=int(rng.integers(100_000_000, 999_999_999)), io=io, tk=tk, t=t, kpi=kpi, dir=direc, name=f"{code}_{mk}_{tag}_{t[2]}", cpm_local=t[3] * costf * fx)
            lis.append(li); io["lis"].append(li)
    w = np.array([li["t"][12] for li in lis]); w = w / w.sum()
    for li, wi in zip(lis, w):
        li["budget"] = sig(total_budget * wi)
        li["target"] = sig(expected_kpi(li["kpi"], li["cpm_local"], li["t"], obj) * (rng.uniform(1.03, 1.12) if li["dir"] == "lower" else rng.uniform(.95, .985)))
        li["creatives"] = [dict(id=int(rng.integers(500_000_000, 999_999_999)), name=f"{code}_{tk_}_{con}_{sz}_v1", size=sz, type=ty, w=wt, start=1)
                           for (sz, ty, con), wt, tk_ in zip(li["t"][13], ([.55, .30, .15] if len(li["t"][13]) == 3 else [.6, .4] if len(li["t"][13]) == 2 else [1.0]), [li["tk"]] * 3)]
        li["freq_cap"] = 8 if li["tk"] == "RTG" else (3 if li["tk"] == "CTV" else 5)
        li["f0"], li["g"] = float(rng.uniform(1.15, 1.5)), float(rng.uniform(.08, .15))
    for io in ios: io["budget"] = round(sum(l["budget"] for l in io["lis"]), 2)
    tgt = next((next(l for l in lis if l["tk"] == p) for p in PREF.get(sc, []) if any(l["tk"] == p for l in lis)), None)
    if tgt is not None and sc == "S03":
        tgt["fatigue"] = True
        for j, c in enumerate(tgt["creatives"]): c["w"] = .6 if j == 0 else .4 / max(1, len(tgt["creatives"]) - 1)
    if tgt is not None and sc == "S13":
        c0 = tgt["creatives"][0]; tgt["creatives"].append(dict(id=int(rng.integers(500_000_000, 999_999_999)), name=c0["name"].replace("_v1", "_v2"), size=c0["size"], type=c0["type"], w=1.6, start=pre_days + e))
    acts = [(n, mult, main, int(rng.integers(10_000_000, 99_999_999))) for n, mult, main in ACTS.get(obj, ACTS["other"])]
    aov = float(rng.uniform(60, 140)) * fx
    pre_days = (wS - fS).days
    for li in lis:
        pp = float(rng.normal(1.0, .03))
        if li is tgt and pos == "landing" and sc in ("S06", "S07", "S08"): pp = .84
        if li is tgt and pos == "landing" and sc == "S09": pp = 1.04
        li["pp"] = pp; li["pre_rev"] = 0.0; li["pre_imps"] = 0
    # ---------- simulate ----------
    rec = []   # per line-item-day records
    for li in lis:
        cum = 0.0; fcum = li["f0"]; cum_imps = 0; reach_prev = 0
        video = li["t"][9] is not None
        for k, day in enumerate(days, start=1):
            kw = k - pre_days
            m = effects(sc, kw, e, li is tgt) if kw >= 1 else dict(effects("S01", 1, 0, False), pace=li["pp"] / (sum(DOWF) / 7))
            ctr_dow = (.94 if day.weekday() >= 5 else 1.0) if b2b else (1.03 if day.weekday() >= 5 else 1.0)
            remaining = li["budget"] - li["pre_rev"] - cum
            R = max(0.0, min(remaining, li["budget"] / F * m["pace"] * DOWF[day.weekday()] * noise(.05)))
            R = round(R, 2)
            atoms = sim_day(li, k, m, R, ctr_dow, obj, kw); tot = totals(atoms, video)
            tmc0 = R / (1 + dsx["markup"]); data = tot["imps"] / 1000 * li["t"][11] * costf * fx; ver = tot["imps"] / 1000 * .05 * fx
            media = max(0.0, (tmc0 - data - ver) / (1 + dsx["pf"])); pfee = media * dsx["pf"]
            mon = dict(media=round(media, 2), pf=round(pfee, 2), data=round(data, 2), ver=round(ver, 2)); mon["tmc"] = round(sum(mon.values()), 2); mon["rev"] = R
            tot.update(mon)
            wr = [a["wrev"] for a in atoms]
            for c in MONEY:
                for a, v in zip(atoms, money_alloc(mon[c], wr)): a[c] = v
            cum += R; cum_imps += tot["imps"]; fcum += li["g"] * m["fgrow"]
            reach = max(reach_prev, int(cum_imps / fcum)) if cum_imps else 0; reach_prev = reach
            mon_imps = int(rng.binomial(tot["imps"], .97)) if tot["imps"] else 0
            ivt_rate = sum(a["imps"] * a["ivt"] for a in atoms) / tot["imps"] if tot["imps"] else 0
            uns_rate = sum(a["imps"] * a["unsafe"] for a in atoms) / tot["imps"] if tot["imps"] else 0
            view_rate = tot["view"] / tot["meas"] if tot["meas"] else 0
            ver_row = dict(mon=mon_imps, ivt=int(rng.binomial(mon_imps, min(.9, ivt_rate))), uns=int(rng.binomial(mon_imps, min(.9, uns_rate))),
                           inview=int(rng.binomial(mon_imps, min(.99, view_rate * float(rng.uniform(.96, 1.02))))))
            rec.append(dict(li=li, k=k, kw=kw, day=day, m=m, atoms=atoms, tot=tot, reach=reach, freq=round(cum_imps / reach, 2) if reach else 0, cum_imps=cum_imps, ver=ver_row))
    # ---------- reports ----------
    def base_dims(r, full=False):
        li = r["li"]; d = {"Date": r["day"].strftime("%Y/%m/%d")}
        if full: d |= {"Partner": "DGS Synthetic Partner", "Partner ID": 1000001, "Advertiser": adv, "Advertiser ID": adv_id, "Advertiser Currency": cur, "Campaign": camp, "Campaign ID": camp_id}
        return d
    std, crt, exr, dvr, geo, agr, vid, rch, fla, vrf = [], [], [], [], [], [], [], [], [], []
    for r in rec:
        li, tot = r["li"], r["tot"]; io = li["io"]; t = li["t"]
        bill = tot["imps"] - int(rng.binomial(tot["imps"], .003)) if tot["imps"] else 0
        std.append(base_dims(r, True) | {"Insertion Order": io["name"], "Insertion Order ID": io["id"], "Line Item": li["name"], "Line Item ID": li["id"], "Line Item Type": t[0]}
                   | metrics(tot, ["imps"]) | {"Billable Impressions": bill} | metrics(tot, ["clicks", "ctr", "tconv", "pc", "pv", "media", "pf", "data", "ver", "tmc", "rev", "meas", "view", "pmeas", "pview", "st", "comp", "vcr"]))
        lid = {"Line Item": li["name"], "Line Item ID": li["id"]}
        crs = {}
        for a in r["atoms"]: crs.setdefault(a["cr"]["id"], []).append(a)
        for cid, al in crs.items():
            c = al[0]["cr"]; d = totals(al, tot["video"]) | {mny: round(sum(a[mny] for a in al), 2) for mny in MONEY}
            crt.append(base_dims(r) | {"Insertion Order": io["name"], "Insertion Order ID": io["id"]} | lid | {"Creative": c["name"], "Creative ID": c["id"], "Creative Size": c["size"], "Creative Type": c["type"]}
                       | metrics(d, ["imps", "clicks", "ctr", "tconv", "pc", "pv", "rev", "meas", "view", "pview", "st", "comp", "vcr"]))
        norm = [a for a in r["atoms"] if a["seg"] == "normal"]; low = [a for a in r["atoms"] if a["seg"] == "lowq"]
        def seg_tot(al): return (totals(al, tot["video"]) | {mny: round(sum(a[mny] for a in al), 2) for mny in MONEY}) if al else None
        nt, lt = seg_tot(norm), seg_tot(low)
        if li["tk"] == "CTV": exl = CTV_EX
        elif li["tk"] == "YT": exl = YT_EX
        elif li["tk"] == "PMP": exl = [("Google Ad Manager", 1, .6, 1, 1), ("Magnite DV+", 2, .4, 1, 1)]
        else: exl = EXCH
        if nt:
            for (ex, exid, ew, vi, ci), d in zip(exl, split(nt, [x[2] for x in exl], view=[x[3] for x in exl], cpm=[x[4] for x in exl])):
                inv = (f"PMP_PremiumPublishers_{mk}_{ex.split()[0]}", 7000000 + exid) if li["tk"] == "PMP" else ((f"PG_{mk}_CTV_PremiumStreaming", 7100000 + exid) if li["tk"] == "CTV" else ("Open Auction", 0))
                exr.append(base_dims(r) | lid | {"Exchange": ex, "Exchange ID": exid, "Inventory Source": inv[0], "Inventory Source ID": inv[1]}
                           | metrics(d, ["imps", "clicks", "ctr", "tconv", "media", "rev", "meas", "view", "pview"]))
        if lt:
            exr.append(base_dims(r) | lid | {"Exchange": "BlueReef Exchange", "Exchange ID": 99, "Inventory Source": "Open Auction", "Inventory Source ID": 0}
                       | metrics(lt, ["imps", "clicks", "ctr", "tconv", "media", "rev", "meas", "view", "pview"]))
        dk = "ctv" if li["tk"] == "CTV" else ("yt" if li["tk"] == "YT" else ("video" if li["tk"] == "OLV" else "display"))
        dl = DEV[dk]
        drows = split(nt, [x[2] for x in dl], ctr=[x[3] for x in dl], cvr=[x[4] for x in dl], view=[x[5] for x in dl], cpm=[x[6] for x in dl]) if nt else [None] * len(dl)
        for (dev, env, *_), d in zip(dl, drows):
            if d is None: continue
            if lt and dev == "Smart Phone" and env == "App":
                for c in list(NAME): d[c] = (d[c] or 0) + (lt[c] or 0) if d[c] is not None else d[c]
            dvr.append(base_dims(r) | lid | {"Device Type": dev, "Environment": env} | metrics(d, ["imps", "clicks", "ctr", "tconv", "rev", "meas", "view", "pview"]))
        if not nt and lt:
            dvr.append(base_dims(r) | lid | {"Device Type": "Smart Phone", "Environment": "App"} | metrics(lt, ["imps", "clicks", "ctr", "tconv", "rev", "meas", "view", "pview"]))
        if tot["imps"]:
            gw = [x[1] for x in regs]; gcv = np.exp(rng.normal(0, .12, len(regs)))
            if li is tgt and sc == "S06": gw = [x[1] if i < 2 else x[1] * .03 for i, x in enumerate(regs)]
            for (rg, _), d in zip(regs, split(tot, gw, cvr=gcv)):
                geo.append(base_dims(r) | lid | {"Country": mk, "Region": rg} | metrics(d, ["imps", "clicks", "ctr", "tconv", "rev"]))
            gsh = GEND.get(vert, [.47, .45, .08]); combos = [(a, g) for a in AGES for g in ("Female", "Male", "Unknown")]
            cw = [AGE_W[AGES.index(a)] * gsh[("Female", "Male", "Unknown").index(g)] for a, g in combos]
            cc = [AGE_CTR[AGES.index(a)] for a, _ in combos]; cv = [AGE_CVR[AGES.index(a)] for a, _ in combos]
            for (a, g), d in zip(combos, split(tot, cw, ctr=cc, cvr=cv)):
                agr.append(base_dims(r) | lid | {"Age": a, "Gender": g} | metrics(d, ["imps", "clicks", "ctr", "tconv", "rev"]))
        if tot["video"]:
            views = tot["comp"] if li["tk"] == "YT" else ""
            skips = (tot["st"] - tot["comp"]) - int(rng.binomial(max(tot["st"] - tot["comp"], 0), .15)) if li["tk"] == "YT" else ""
            vid.append(base_dims(r) | lid | {"Line Item Type": t[0]} | metrics(tot, ["imps", "st", "q1", "mid", "q3", "comp", "vcr"]) | {"TrueView: Views": views, "Skips (Video)": skips} | metrics(tot, ["rev"]))
        rch.append(base_dims(r) | lid | {"Unique Reach: Impression Reach": r["reach"], "Unique Reach: Average Impression Frequency": r["freq"], "Impressions": r["cum_imps"]})
        clicks = tot["clicks"]; main_pc_true = tot["pc_true"]
        for an, mult, main, aid in acts:
            if main: pc, pv = tot["pc"], tot["pv"]
            else:
                pc = int(rng.poisson(main_pc_true * mult)); pv = int(rng.poisson(tot["pv"] / max(r["m"]["track"], .04) * mult * .8)) if obj in CONV_OBJ else 0
            val = round((pc + pv) * aov * noise(.05), 2) if an == "Purchase" else ""
            fla.append(base_dims(r) | lid | {"Floodlight Activity Name": an, "Floodlight Activity ID": aid, "Post-Click Conversions": pc, "Post-View Conversions": pv, "Total Conversions": pc + pv, "Conversion Value (Adv Currency)": val})
        v = r["ver"]
        vrf.append(base_dims(r) | lid | {"Monitored Impressions": v["mon"], "Brand Safe Impressions": v["mon"] - v["uns"], "Brand Unsafe Impressions": v["uns"], "Brand Unsafe Rate": pct(v["uns"], v["mon"]),
                                         "IVT Impressions": v["ivt"], "IVT Rate": pct(v["ivt"], v["mon"]), "In-View Impressions": v["inview"], "In-View Rate": pct(v["inview"], v["mon"]), "Measured By": "3P verification vendor (synthetic)"})
    # time of day at IO level
    tod = []
    for io in ios:
        for day in days:
            rs = [r for r in rec if r["li"]["io"] is io and r["day"] == day and r["tot"]["imps"]]
            if not rs: continue
            tt = {c: sum(r["tot"][c] for r in rs) for c in ("imps", "clicks", "pc", "pv", "meas", "view")} | {mny: round(sum(r["tot"][mny] for r in rs), 2) for mny in MONEY} | {"video": False}
            for h, d in zip(range(24), split(tt, HOURS)):
                tod.append({"Date": day.strftime("%Y/%m/%d"), "Insertion Order": io["name"], "Insertion Order ID": io["id"], "Time of Day": h} | metrics(d, ["imps", "clicks", "ctr", "tconv", "rev"]))
    D = ["Date"]; L = ["Line Item", "Line Item ID"]
    write_dv(f"{dout}/01_DV360_Standard_Daily_LineItem.csv", std, D + ["Partner", "Partner ID", "Advertiser", "Advertiser ID", "Advertiser Currency", "Campaign", "Campaign ID", "Insertion Order", "Insertion Order ID"] + L + ["Line Item Type"], drange, adv_id)
    write_dv(f"{dout}/02_DV360_Creative.csv", crt, D + ["Insertion Order", "Insertion Order ID"] + L + ["Creative", "Creative ID", "Creative Size", "Creative Type"], drange, adv_id)
    write_dv(f"{dout}/03_DV360_Exchange_InventorySource.csv", exr, D + L + ["Exchange", "Exchange ID", "Inventory Source", "Inventory Source ID"], drange, adv_id)
    write_dv(f"{dout}/04_DV360_Device_Environment.csv", dvr, D + L + ["Device Type", "Environment"], drange, adv_id)
    write_dv(f"{dout}/05_DV360_Geography.csv", geo, D + L + ["Country", "Region"], drange, adv_id)
    write_dv(f"{dout}/06_DV360_Age_Gender.csv", agr, D + L + ["Age", "Gender"], drange, adv_id)
    write_dv(f"{dout}/07_DV360_TimeOfDay_InsertionOrder.csv", tod, D + ["Insertion Order", "Insertion Order ID", "Time of Day"], drange, adv_id)
    if vid: write_dv(f"{dout}/08_DV360_Video.csv", vid, D + L + ["Line Item Type"], drange, adv_id)
    write_dv(f"{dout}/09_DV360_UniqueReach_Cumulative.csv", rch, D + L, drange, adv_id, total=False)
    write_dv(f"{dout}/10_DV360_Floodlight_Activity.csv", fla, D + L + ["Floodlight Activity Name", "Floodlight Activity ID"], drange, adv_id)
    write_dv(f"{dout}/11_3P_Verification_BrandSafety_IVT.csv", vrf, D + L, drange, adv_id, footer=False)
    # change history
    def ts(k, hh): return f"{days[pre_days + k - 1]:%Y-%m-%d} {hh} UTC"
    ch = [(ts(2, "09:12:00"), "Insertion Order", ios[0]["id"], ios[0]["name"], "Details", "", "Weekly optimisation review scheduled (Mondays)", "planner.k@agency.example"),
          (ts(3, "14:40:00"), "Creative", lis[0]["creatives"][0]["id"], lis[0]["creatives"][0]["name"], "Click-through URL", "...?utm_campaign=" + code.lower(), "...?utm_campaign=" + code.lower() + "&utm_content=v1", "adops.r@agency.example")]
    ch += [(f"{fS:%Y-%m-%d} 00:05:00 UTC", "Insertion Order", io["id"], io["name"], "Status", "Draft", "Active", "trader.m@agency.example") for io in ios]
    if tgt is not None and e:
        tn, tid = tgt["name"], tgt["id"]
        sx = {"S04": [("Viewability Targeting Active View", "0.70", "None"), ("Inventory Source Targeting - Include", "Selected exchanges (7)", "All exchanges")],
              "S06": [("Geography Targeting - Include", "All regions", f"{regs[0][0]}; {regs[1][0]}"), ("Audience Targeting - Include", "In-market (category)", "In-market (category) AND 1P high-intent list")],
              "S07": [("Inventory Source Targeting - Include", "Open auction + deals", "Deals only")],
              "S08": [("Frequency Exposures", "8 per Weeks", "2 per Weeks")],
              "S09": [("Pacing Rate", "Even", "ASAP"), ("Bid Strategy Value", "1.00x", "1.40x")],
              "S10": [("Audience Targeting - Include", "1P: SiteVisitors_30d", "1P: CRM_Lapsed_2024")],
              "S11": [("Inventory Source Targeting - Include", "Selected exchanges (7)", "Selected exchanges (8): + BlueReef Exchange")],
              "S13": [("Bid Strategy Value", "1.00x", "1.35x"), ("Creative Assignments", "v1 creatives", "+ " + tgt["creatives"][-1]["name"])]}.get(sc, [])
        for fld, old, new in sx: ch.append((ts(e, "08:30:00") if e > 1 or sc != "S06" else ts(1, "06:05:00"), "Line Item", tid, tn, fld, old, new, "trader.m@agency.example"))
    chdf = pd.DataFrame(ch, columns=["Date/Time (UTC)", "Entity Type", "Entity ID", "Entity Name", "Field", "Old Value", "New Value", "Changed By"]).sort_values("Date/Time (UTC)")
    chdf.to_csv(f"{dout}/12_DV360_Change_History.csv", index=False)
    # SDF-like settings + brief
    sdf_io = [{"Io Id": io["id"], "Campaign Id": camp_id, "Name": io["name"], "Timestamp": "2026-12-08T05:59:00Z", "Status": "Active", "Io Type": "standard",
               "Pacing": "Flight", "Pacing Rate": "Even", "Pacing Amount": "", "Frequency Enabled": "TRUE", "Frequency Exposures": 10, "Frequency Period": "Weeks", "Frequency Amount": 1,
               "Kpi Type": io["lis"][0]["kpi"], "Kpi Value": io["lis"][0]["target"], "Budget Type": "Amount", "Budget Segments": f"({io['budget']:.2f}; {fS:%m/%d/%Y}; {fE:%m/%d/%Y}; ; ;);",
               "Auto Budget Allocation": "FALSE", "Billable Outcome": "Impression"} for io in ios]
    pd.DataFrame(sdf_io).to_csv(f"{dout}/00_SDF-InsertionOrders.csv", index=False)
    sdf_li = []
    for li in lis:
        t = li["t"]; deal = li["tk"] in ("PMP", "CTV")
        sdf_li.append({"Line Item Id": li["id"], "Io Id": li["io"]["id"], "Type": t[0], "Subtype": t[1], "Name": li["name"], "Timestamp": "2026-12-08T05:59:00Z", "Status": "Active",
                       "Start Date": f"{fS:%m/%d/%Y} 00:00", "End Date": f"{fE:%m/%d/%Y} 23:59", "Budget Type": "Amount", "Budget Amount": li["budget"], "Pacing": "Flight",
                       "Pacing Rate": "ASAP" if (sc == "S09" and li is tgt) else "Even", "Frequency Enabled": "TRUE",
                       "Frequency Exposures": 2 if (sc == "S08" and li is tgt) else li["freq_cap"], "Frequency Period": "Weeks", "Frequency Amount": 1,
                       "Partner Revenue Model": f"TMCM, {dsx['markup'] * 100:.2f}", "Conversion Counting Type": "Count all" if obj in CONV_OBJ else "Count post-click",
                       "Conversion Floodlight Activity Ids": next(a[3] for a in acts if a[2]), "Fees": f"(CPM Fee; Third-party verification; {0.05 * fx:.2f}; Advertiser; False;);",
                       "Bid Strategy Type": ("Maximize" if li["kpi"] in ("CPA", "CPC") else "Fixed"), "Bid Strategy Unit": li["kpi"] if li["kpi"] in ("CPA", "CPC") else "CPM",
                       "Bid Strategy Value": sig(li["cpm_local"] * .78) if li["kpi"] not in ("CPA", "CPC") else "",
                       "Creative Assignments": ";".join(str(c["id"]) for c in li["creatives"]) + ";",
                       "Geography Targeting - Include": f"{regs[0][0]}; {regs[1][0]}" if (sc == "S06" and li is tgt) else f"{mk} (all regions)",
                       "Viewability Targeting Active View": "None" if (sc == "S04" and li is tgt) or li["tk"] in ("CTV", "YT") else "0.70",
                       "Inventory Source Targeting - Include": "Deals only" if deal else ("All exchanges" if sc == "S04" and li is tgt else ("Selected exchanges (8)" if sc == "S11" and li is tgt else "Selected exchanges (7)")),
                       "Private Deal Group Targeting Include": (f"PMP_PremiumPublishers_{mk}" if li["tk"] == "PMP" else f"PG_{mk}_CTV_PremiumStreaming") if deal else "",
                       "Audience Targeting - Include": "1P: CRM_Lapsed_2024" if (sc == "S10" and li is tgt) else ("1P: SiteVisitors_30d" if li["tk"] == "RTG" else "In-market / affinity (category)"),
                       "Brand Safety Custom Settings": "Standard; exclusion list v2", "Third Party Verification Services": "Synthetic 3P verification"})
    pd.DataFrame(sdf_li).to_csv(f"{dout}/00_SDF-LineItems.csv", index=False)
    brief = {"dataset_id": ds, "document": "Signed insertion order summary and media brief (synthetic)", "advertiser": adv, "advertiser_id": adv_id, "vertical": vert, "market": mk, "currency": cur,
             "campaign": {"name": camp, "id": camp_id, "objective": obj, "flight_start": fS.isoformat(), "flight_end": fE.isoformat(), "flight_days": F},
             "budget": {"total": round(sum(l["budget"] for l in lis), 2), "basis": "Revenue (Adv Currency): advertiser-billed amount incl. platform, data and verification fees and partner markup",
                        "insertion_orders": [{"io_id": io["id"], "name": io["name"], "budget": io["budget"], "pacing": "Even"} for io in ios]},
             "line_items": [{"line_item_id": li["id"], "name": li["name"], "io_id": li["io"]["id"], "type": li["t"][0], "budget": li["budget"],
                             "kpi": {"type": li["kpi"], "target": li["target"], "direction": f"{li['dir']} is better"}, "frequency_cap_per_week": li["freq_cap"]} for li in lis],
             "guardrails": {"viewability_min_pct": 70, "viewability_applies_to": "Display, Video and YouTube line items (not Connected TV)", "ivt_max_pct": 2.0, "brand_unsafe_max_pct": 0.5},
             "data_window": {"start": fS.isoformat(), "end": wE.isoformat(), "stage_at_as_of_date": pos, "flight_days_elapsed": pre_days + 10},
             "pacing_rule": {"method": "cumulative revenue from flight start vs even pacing: budget x flight days elapsed / flight days", "on_track_pct": [90, 110]},
             "performance_rule": {"window": "trailing 3 days", "index": "target/actual for lower-is-better KPIs; actual/target for higher-is-better", "good_if_index_at_least": 0.95},
             "conversion_counting": "Total Conversions = post-click + post-view on the main Floodlight activity: " + next(a[0] for a in acts if a[2])}
    write_io_xlsx(brief, f"{dout}/00_Media_Brief_IO.xlsx", cur)
    # ---------- ground truth ----------
    for li in lis:
        rs = [r for r in rec if r["li"] is li]; cum = li["pre_rev"]
        for i, r in enumerate(rs):
            cum += r["tot"]["rev"]; fd = (r["day"] - fS).days + 1; exp = li["budget"] * fd / F; pacing = cum / exp * 100
            win = rs[max(0, i - 2): i + 1]
            s = {"rev": sum(x["tot"]["rev"] for x in win), "conv": sum(x["tot"]["pc"] + x["tot"]["pv"] for x in win), "clicks": sum(x["tot"]["clicks"] for x in win),
                 "view": sum(x["tot"]["view"] for x in win), "comp": sum((x["tot"]["comp"] or 0) for x in win), "st": sum((x["tot"]["st"] or 0) for x in win)}
            val = kpi_val(li["kpi"], s); idx = 0.0 if val is None else (li["target"] / val if li["dir"] == "lower" else val / li["target"])
            meas3 = sum(x["tot"]["meas"] for x in win); v3 = s["view"] / meas3 * 100 if meas3 else 0
            ivt = r["ver"]["ivt"] / r["ver"]["mon"] * 100 if r["ver"]["mon"] else 0; uns = r["ver"]["uns"] / r["ver"]["mon"] * 100 if r["ver"]["mon"] else 0
            pst = "Under" if pacing < 90 else ("Over" if pacing > 110 else "On track")
            if li["budget"] - cum <= .01 * li["budget"] and fd < F: pst = "Over (budget exhausted early)"
            good_p = pst == "On track"; good_k = idx >= .95
            quad = {(True, True): "Q1 Good pacing / Good performance", (True, False): "Q2 Good pacing / Low performance",
                    (False, True): "Q3 Low pacing / Good performance", (False, False): "Q4 Low pacing / Low performance"}[(good_p, good_k)]
            k = r["kw"]; dq = k >= 1 and sc == "S05" and e <= k <= e + 2 and li["kpi"] == "CPA"
            active = k >= 1 and ((sc == "S02" and k >= e) or (sc == "S05" and e <= k <= e + 2) or (li is tgt and (k >= e or sc in ("S03", "S13"))))
            cause = SC[sc][0] if active else "No injected issue"
            if sc == "S13" and li is tgt and k >= 1: cause = "Low bid + weak creative" if k < e else "Recovering after optimisation (bid +35%, new creative)"
            if k < 1 and li is tgt and pos == "landing" and sc in ("S06", "S07", "S08"): cause = "Pre-existing mild under-delivery (about 84% of plan) before the setting change"
            act = SC[sc][3] if active else {"Q1": "Protect and scale gradually", "Q2": "Fix efficiency (use the driver tree)", "Q3": "Unlock delivery", "Q4": "Rebuild or reallocate"}[quad[:2]]
            if pst.startswith("Over") and not active: act = "Re-pace first (daily cap / even pacing), then review performance"
            truth.append({"dataset_id": ds, "date": r["day"].isoformat(), "flight_day": fd, "io_id": li["io"]["id"], "line_item_id": li["id"], "line_item_name": li["name"],
                          "budget": li["budget"], "daily_pacing_pct": round(r["tot"]["rev"] / (li["budget"] / F) * 100, 1), "cum_revenue": round(cum, 2), "expected_cum_revenue": round(exp, 2), "pacing_pct": round(pacing, 1), "pacing_status": pst,
                          "kpi_type": li["kpi"], "kpi_target": li["target"], "kpi_actual_3d": None if val is None else round(val, 4), "kpi_index": round(idx, 3),
                          "performance_status": "Good" if good_k else "Low", "quadrant": quad, "viewability_3d_pct": round(v3, 1),
                          "viewability_breach": li["tk"] not in ("CTV",) and v3 < 70, "ivt_pct": round(ivt, 2), "ivt_breach": ivt > 2, "brand_unsafe_pct": round(uns, 2),
                          "brand_unsafe_breach": uns > .5, "budget_exhausted": pst.startswith("Over (budget"), "data_quality_flag": dq, "injected_cause": cause, "expected_action": act})
    if ds == "DS14":
        example = {"dataset": folder, "lines": [{"name": li["name"], "kpi": li["kpi"], "rows": [x for x in truth if x["line_item_id"] == li["id"]]} for li in lis if li["tk"] in ("APP", "YT")]}
    ef = pre_days + e if e else 0; e1, e2 = ef + 1, ef + 2
    nm, what, quad_exp, act, where = SC[sc]
    if sc == "S03": quad_exp = quad_exp.replace("about day 6", f"about day {pre_days + 6}")
    if pos == "landing" and sc in ("S06", "S07", "S08"): what = what + " Before the window the line was already pacing about 84% of plan."
    keys.append({"dataset_id": ds, "folder": folder, "scenario_code": sc, "scenario_name": nm, "what_was_injected": what.format(e=ef, e1=e1, e2=e2),
                 "event_flight_day": ef or "", "event_date": days[ef - 1].isoformat() if e else "", "target_line_item_id": tgt["id"] if tgt is not None else "ALL" if sc in ("S02", "S05") else "",
                 "target_line_item_name": tgt["name"] if tgt is not None else "", "where_it_shows": where.format(e=ef), "expected_quadrant": quad_exp.format(e=ef, e2=e2), "expected_action": act})
    manifest.append({"dataset_id": ds, "folder": folder, "advertiser": adv, "vertical": vert, "market": mk, "currency": cur, "objective": obj,
                     "flight_start": fS.isoformat(), "flight_end": fE.isoformat(), "flight_days": F, "data_start": fS.isoformat(), "as_of_date": wE.isoformat(), "stage_at_as_of": pos, "days_of_data": pre_days + 10,
                     "insertion_orders": len(ios), "line_items": len(lis), "total_budget": round(sum(l["budget"] for l in lis), 2),
                     "line_item_types": "; ".join(sorted({l["t"][0] for l in lis})), "kpis": "; ".join(sorted({l["kpi"] for l in lis}))})

pd.DataFrame(manifest).to_csv(f"{OUT}/datasets_manifest.csv", index=False)
pd.DataFrame(keys).to_csv(f"{OUT}/_answer_key/scenario_key.csv", index=False)
tr = pd.DataFrame(truth); tr.to_csv(f"{OUT}/_answer_key/daily_line_item_truth.csv", index=False)
shutil.copy(__file__, f"{OUT}/_answer_key/gen_dv360.py")
json.dump(example, open(f"{BASE}/example_for_deck.json", "w"), indent=1, default=str)
print("datasets:", len(manifest), "| truth rows:", len(tr))
print(tr.groupby("quadrant").size())
summ = tr[tr.injected_cause != "None"].groupby(["dataset_id", "injected_cause"])["quadrant"].agg(lambda s: s.value_counts().index[0])
print(summ.to_string())
