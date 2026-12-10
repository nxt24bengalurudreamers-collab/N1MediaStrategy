"""Pivot KPI definitions and the arithmetic on summed columns (optimization_svc/config/pivot_kpis_v1.json).

A KPI is a sum of one column, or a ratio of two summed columns times a scale. Ratios are never averaged across rows.
A KPI whose columns are missing from a file is not computed for that file (it is listed as unavailable).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

import pandas as pd

from platform_svc.common.helpers import ApiError

from ..config import resolve


@lru_cache(maxsize=4)
def _load(path_text: str, mtime: float) -> dict:
    return json.loads(open(path_text, encoding="utf-8").read())


def load_kpi_defs(path: str) -> dict:
    p = resolve(path)
    if not p.exists():
        raise ApiError(500, "CONFIG_MISSING", "the pivot KPI file set in OPTIMIZATION_PIVOT_KPIS_FILE was not found")
    return _load(str(p), p.stat().st_mtime)


def to_number(series: pd.Series) -> pd.Series:
    """Text cells to numbers: '1,234' -> 1234, '96.37%' -> 0.9637, '' -> NaN."""
    text = series.astype(str).str.strip()
    pct = text.str.endswith("%")
    cleaned = text.str.replace(r"[,%\s]", "", regex=True).replace({"": None, "nan": None, "None": None})
    values = pd.to_numeric(cleaned, errors="coerce")
    return values.where(~pct, values / 100.0)


def column_map(columns: list[str], defs: dict) -> dict[str, str]:
    """Standard column name (spend, impressions, ...) -> the file's column, for the columns this file has."""
    present = {c.strip().lower(): c for c in columns}
    out = {}
    for std, candidates in defs["columns"].items():
        for candidate in candidates:
            if candidate.lower() in present:
                out[std] = present[candidate.lower()]
                break
    return out


def numeric_frame(frame: pd.DataFrame, cmap: dict[str, str]) -> pd.DataFrame:
    """A copy of the frame with one numeric column per standard name (the original columns are kept)."""
    out = frame.copy()
    for std, col in cmap.items():
        out[f"__{std}"] = to_number(frame[col]).fillna(0.0)
    return out


def available_kpis(cmap: dict[str, str], defs: dict) -> tuple[list[dict], list[dict]]:
    """(KPIs this file supports, KPIs it does not with the missing standard columns)."""
    ok, missing = [], []
    for kpi in defs["kpis"]:
        need = [kpi["column"]] if kpi["kind"] == "sum" else [kpi["numerator"], kpi["denominator"]]
        lacking = [n for n in need if n not in cmap]
        (missing if lacking else ok).append({**kpi, "missing": lacking} if lacking else kpi)
    return ok, missing


def kpi_values(sums: dict[str, float], kpis: list[dict]) -> dict[str, float | None]:
    """KPI values from summed standard columns. A zero denominator gives None (not computable)."""
    out: dict[str, float | None] = {}
    for kpi in kpis:
        if kpi["kind"] == "sum":
            out[kpi["key"]] = round(float(sums.get(kpi["column"], 0.0)), 4)
        else:
            den = float(sums.get(kpi["denominator"], 0.0))
            num = float(sums.get(kpi["numerator"], 0.0))
            out[kpi["key"]] = round(num / den * kpi.get("scale", 1), 6) if den else None
    return out


def kpi_key_for(name: str, defs: dict) -> str | None:
    """The KPI key for a brief KPI name ('Video completion rate' -> 'vcr'); None when unknown."""
    lowered = re.sub(r"\s+", " ", (name or "").strip().lower())
    aliases = defs.get("kpi_aliases", {})
    if lowered in aliases:
        return aliases[lowered]
    keys = {k["key"] for k in defs["kpis"]}
    return lowered if lowered in keys else None


def kpi_index(actual: float | None, target: float | None, direction: str) -> float | None:
    """Brief rule: target/actual for lower-is-better KPIs, actual/target for higher-is-better. None if not computable."""
    if actual is None or not target:
        return None
    if direction == "lower_is_better":
        return round(target / actual, 4) if actual else None
    return round(actual / target, 4)
