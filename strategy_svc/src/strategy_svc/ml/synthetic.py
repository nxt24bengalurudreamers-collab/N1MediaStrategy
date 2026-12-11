"""Synthetic timing history (seeded, so the same seed always gives the same file).

The KPI index is built from known effects plus noise, so the models have real structure to learn and we can check
that they find it:
- start-date seasonality per domain: launching about LEAD_DAYS before a demand peak is best (the learning phase ends
  as demand rises); launching on the peak or after it is worse;
- day of week and daypart curves that differ by domain and device;
- device by channel, gender and age by subdomain, geography by market, creative by funnel stage;
- longer flights gain a little (less learning-phase share), very short ones lose.
All values are fictional. No company, brand or person is in the data.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .schema import (AGE_BANDS, AUDIENCES, CHANNELS, COLUMNS, CREATIVES, DAYPARTS, DAYS, DEVICES, DOMAINS, GENDERS,
                     GEO_REGIONS, MARKETS, OBJECTIVES, STAGES)

LEAD_DAYS = 8
# Demand peaks per domain as (month, day, strength). Strength is the extra KPI index at the best start.
PEAKS = {
    "FMCG": [(11, 26, 0.22), (2, 8, 0.12), (7, 4, 0.08)],
    "Apparel": [(11, 27, 0.25), (8, 15, 0.15), (3, 20, 0.08)],
    "Automotive": [(3, 15, 0.15), (9, 15, 0.12), (12, 20, 0.10)],
    "Beauty": [(12, 10, 0.20), (5, 10, 0.15), (2, 14, 0.12)],
    "Consumer electronics": [(11, 27, 0.30), (9, 20, 0.18), (12, 18, 0.12)],
    "Financial services": [(1, 15, 0.18), (4, 10, 0.12), (10, 1, 0.06)],
    "Retail": [(11, 27, 0.28), (12, 15, 0.18), (8, 20, 0.10)],
    "Telecom": [(9, 20, 0.20), (11, 27, 0.14), (1, 10, 0.08)],
    "Travel": [(1, 20, 0.22), (6, 1, 0.18), (10, 10, 0.08)],
}
# Day-of-week multipliers (Mon..Sun) by domain group.
DOW = {
    "weekend": [0.94, 0.95, 0.97, 1.00, 1.05, 1.10, 1.07],
    "weekday": [1.06, 1.07, 1.05, 1.03, 0.98, 0.91, 0.92],
    "midweek": [0.99, 1.04, 1.06, 1.05, 1.00, 0.95, 0.96],
}
DOW_GROUP = {"FMCG": "weekend", "Apparel": "weekend", "Retail": "weekend", "Beauty": "weekend",
             "Travel": "midweek", "Automotive": "weekend", "Consumer electronics": "midweek",
             "Financial services": "weekday", "Telecom": "midweek"}
# Daypart multipliers per device.
DAYPART = {
    "mobile":  [0.92, 1.02, 0.98, 1.08, 1.10, 0.95],
    "desktop": [0.90, 1.08, 1.10, 0.98, 0.90, 0.84],
    "ctv":     [0.80, 0.85, 0.88, 1.08, 1.22, 1.00],
    "tablet":  [0.88, 0.98, 1.00, 1.06, 1.08, 0.90],
}
DEVICE_BY_CHANNEL = {
    "search": {"mobile": 1.04, "desktop": 1.06, "ctv": 0.70, "tablet": 0.95},
    "social": {"mobile": 1.10, "desktop": 0.90, "ctv": 0.80, "tablet": 0.97},
    "programmatic": {"mobile": 1.00, "desktop": 0.96, "ctv": 1.12, "tablet": 0.95},
}
CREATIVE_BY_STAGE = {
    "awareness": {"video_15s": 1.08, "video_30s": 1.06, "display_static": 0.93, "display_rich": 1.00,
                  "carousel": 0.98, "text_ad": 0.85},
    "consideration": {"video_15s": 1.00, "video_30s": 1.04, "display_static": 0.95, "display_rich": 1.05,
                      "carousel": 1.07, "text_ad": 0.97},
    "conversion": {"video_15s": 0.92, "video_30s": 0.90, "display_static": 1.00, "display_rich": 1.02,
                   "carousel": 1.04, "text_ad": 1.10},
}
GEO = {"metro_tier1": 1.05, "metro_tier2": 1.02, "suburban": 1.00, "rural": 0.93, "coastal": 1.01}
AUDIENCE_BY_STAGE = {
    "awareness": {"prospecting": 1.05, "retargeting": 0.92, "lookalike": 1.02, "contextual": 1.04},
    "consideration": {"prospecting": 0.98, "retargeting": 1.04, "lookalike": 1.05, "contextual": 1.00},
    "conversion": {"prospecting": 0.90, "retargeting": 1.12, "lookalike": 1.03, "contextual": 0.95},
}


def _seed_effect(seed: int, *parts: str, spread: float = 0.06) -> float:
    """A fixed pseudo-random multiplier for a combination (for example subdomain x gender)."""
    return 1.0 + spread * (2 * _stable_hash(seed, parts) - 1)


def _stable_hash(seed: int, parts: tuple) -> float:
    """FNV-1a over the text, scaled to 0..1. Python's hash() changes per process, so it is not used."""
    text = f"{seed}|" + "|".join(parts)
    value = 2166136261
    for ch in text.encode("utf-8"):
        value = ((value ^ ch) * 16777619) & 0xFFFFFFFF
    return value / 0xFFFFFFFF


def season_effect(domain: str, start: date) -> float:
    """Extra KPI index from the start date: a bump when the start is about LEAD_DAYS before a peak."""
    bonus = 0.0
    for month, day, strength in PEAKS[domain]:
        best = []
        for year in (start.year - 1, start.year, start.year + 1):
            peak = date(year, month, day)
            best.append((start - (peak - timedelta(days=LEAD_DAYS))).days)
        gap = min(best, key=abs)
        # Late starts (after the best day) fall off faster than early ones.
        width = 9.0 if gap <= 0 else 5.0
        bonus += strength * math.exp(-(gap / width) ** 2)
    return 1.0 + bonus


def kpi_index(row: dict, seed: int) -> float:
    start = row["start_date"]
    value = 1.0
    value *= season_effect(row["domain"], start)
    value *= DOW[DOW_GROUP[row["domain"]]][DAYS.index(row["day_of_week"])]
    value *= DAYPART[row["device"]][DAYPARTS.index(row["daypart"])]
    value *= DEVICE_BY_CHANNEL[row["channel"]][row["device"]]
    value *= CREATIVE_BY_STAGE[row["funnel_stage"]][row["creative_format"]]
    value *= AUDIENCE_BY_STAGE[row["funnel_stage"]][row["audience_type"]]
    value *= GEO[row["geo_region"]] * _seed_effect(seed, row["market"], row["geo_region"], spread=0.03)
    value *= _seed_effect(seed, row["subdomain"], row["gender"], spread=0.07)
    value *= _seed_effect(seed, row["subdomain"], row["age_band"], spread=0.08)
    value *= 0.90 + 0.10 * min(1.0, row["flight_days"] / 35)
    return value


def generate(rows: int, seed: int, start_from: date, years: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    span = years * 365
    domains = list(DOMAINS)
    records = []
    campaign = 0
    while len(records) < rows:
        campaign += 1
        domain = domains[rng.integers(len(domains))]
        subdomain = DOMAINS[domain][rng.integers(len(DOMAINS[domain]))]
        objective = OBJECTIVES[rng.integers(len(OBJECTIVES))]
        market = MARKETS[rng.integers(len(MARKETS))]
        start = start_from + timedelta(days=int(rng.integers(span)))
        flight = int(rng.choice([14, 21, 28, 30, 35, 42, 56, 60]))
        slices = int(rng.integers(3, 9))      # each campaign gives 3 to 8 delivery slices
        for _ in range(slices):
            if len(records) >= rows:
                break
            channel = CHANNELS[rng.integers(3)]
            stage = STAGES[rng.integers(3)]
            row = {
                "record_id": f"MLH-{len(records) + 1:05d}", "campaign_ref": f"SYN-C{campaign:04d}",
                "domain": domain, "subdomain": subdomain, "objective": objective, "market": market,
                "channel": channel, "funnel_stage": stage, "start_date": start, "flight_days": flight,
                "day_of_week": DAYS[rng.integers(7)], "daypart": DAYPARTS[rng.integers(len(DAYPARTS))],
                "device": DEVICES[rng.integers(len(DEVICES))], "gender": GENDERS[rng.integers(3)],
                "age_band": AGE_BANDS[rng.integers(len(AGE_BANDS))],
                "geo_region": GEO_REGIONS[rng.integers(len(GEO_REGIONS))],
                "creative_format": CREATIVES[rng.integers(len(CREATIVES))],
                "audience_type": AUDIENCES[rng.integers(len(AUDIENCES))],
                "daily_budget_usd": float(round(rng.lognormal(7.2, 0.6), 2)),
            }
            index = kpi_index(row, seed) * float(rng.lognormal(0, 0.06))
            cpm = round(float(rng.uniform(4, 14)) / max(index, 0.3) ** 0.5, 2)
            impressions = int(row["daily_budget_usd"] / cpm * 1000)
            clicks = int(impressions * 0.004 * index)
            row.update({"impressions": impressions, "clicks": clicks, "conversions": int(clicks * 0.05 * index),
                        "cpm_usd": cpm, "kpi_index": round(index, 4)})
            records.append(row)
    frame = pd.DataFrame(records, columns=COLUMNS)
    frame["start_date"] = pd.to_datetime(frame["start_date"]).dt.date.astype(str)
    return frame
