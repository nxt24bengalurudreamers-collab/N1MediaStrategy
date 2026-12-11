"""Column schema of the timing history dataset and the features the models see.

One row is one delivery slice of a past campaign: the campaign's domain, start date and flight, plus one day of week,
daypart, device, gender, age band, geography and creative format. The target is `kpi_index` (1.0 = domain baseline;
higher is better). Outcome columns are kept for reading but never used as features (they would leak the target).
"""
from __future__ import annotations

import math
from datetime import date

import pandas as pd

DATASET_VERSION = "ml_timing_history.v1"

# Category values. Domains and subdomains match the historical memory table.
DOMAINS = {
    "FMCG": ["Snacks", "Beverages", "Household care", "Packaged food"],
    "Apparel": ["Sportswear", "Running shoes", "Fashion retail"],
    "Automotive": ["EV", "SUV", "Dealer network"],
    "Beauty": ["Skincare", "Cosmetics", "Haircare"],
    "Consumer electronics": ["Smartphones", "Audio"],
    "Financial services": ["Banking", "Fintech app", "Insurance", "Home loans"],
    "Retail": ["Grocery retail", "Department store", "Home retail", "Outdoor retail"],
    "Telecom": ["Mobile plans", "Broadband", "Telecom app"],
    "Travel": ["Airline", "Hotels", "Holiday packages"],
}
OBJECTIVES = ["Awareness", "Consideration", "Conversion", "Lead gen", "App installs"]
MARKETS = ["US", "UK", "IN", "CA", "AU", "DE"]
CHANNELS = ["search", "social", "programmatic"]
STAGES = ["awareness", "consideration", "conversion"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAYPARTS = ["early_morning", "morning", "afternoon", "evening", "prime_night", "late_night"]
DEVICES = ["mobile", "desktop", "ctv", "tablet"]
GENDERS = ["female", "male", "all"]
AGE_BANDS = ["18-24", "25-34", "35-44", "45-54", "55+"]
GEO_REGIONS = ["metro_tier1", "metro_tier2", "suburban", "rural", "coastal"]
CREATIVES = ["video_15s", "video_30s", "display_static", "display_rich", "carousel", "text_ad"]
AUDIENCES = ["prospecting", "retargeting", "lookalike", "contextual"]

CATEGORICAL = ["domain", "subdomain", "objective", "market", "channel", "funnel_stage", "start_dow", "day_of_week",
               "daypart", "device", "gender", "age_band", "geo_region", "creative_format", "audience_type"]
NUMERIC = ["start_month", "start_doy_sin", "start_doy_cos", "flight_days", "daily_budget_usd"]
FEATURES = CATEGORICAL + NUMERIC
TARGET = "kpi_index"

# Columns written to the dataset file (24), in order.
COLUMNS = ["record_id", "campaign_ref", "domain", "subdomain", "objective", "market", "channel", "funnel_stage",
           "start_date", "flight_days", "day_of_week", "daypart", "device", "gender", "age_band", "geo_region",
           "creative_format", "audience_type", "daily_budget_usd", "impressions", "clicks", "conversions", "cpm_usd",
           TARGET]


def calendar_features(start: date) -> dict:
    doy = start.timetuple().tm_yday
    return {"start_month": start.month, "start_dow": DAYS[start.weekday()],
            "start_doy_sin": math.sin(2 * math.pi * doy / 365.25), "start_doy_cos": math.cos(2 * math.pi * doy / 365.25)}


def to_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Dataset rows (or candidate rows with a start_date column) to the model feature frame."""
    starts = pd.to_datetime(frame["start_date"]).dt.date
    cal = pd.DataFrame([calendar_features(d) for d in starts], index=frame.index)
    out = pd.concat([frame.drop(columns=[c for c in cal.columns if c in frame.columns]), cal], axis=1)
    out = out[FEATURES].copy()
    for col in CATEGORICAL:
        out[col] = out[col].astype(str)
    for col in NUMERIC:
        out[col] = out[col].astype(float)
    return out
