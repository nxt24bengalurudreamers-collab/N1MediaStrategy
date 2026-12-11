"""Pivot tables for optimization v1 (doc/data/optimization_v1_pipeline.md section 4).

One pivot per dimension file, grouped by that file's dimension columns only: geography and its KPIs, device and its
KPIs, creative and its KPIs. Dimensions are never crossed with each other (decision D-077). Two structural pivots
come from the line item source file: line item totals (pacing and KPI against target) and day totals (run rate).
"""
from __future__ import annotations

import csv
import io

import pandas as pd

from .kpis import available_kpis, column_map, kpi_values, numeric_frame

IO_ID, IO_NAME, LI_ID, LI_NAME = "Insertion Order ID", "Insertion Order", "Line Item ID", "Line Item"


def _sums(group: pd.DataFrame, cmap: dict[str, str]) -> dict[str, float]:
    return {std: float(group[f"__{std}"].sum()) for std in cmap}


def _id(value) -> str:
    return str(value).strip().replace(".0", "")


def dimension_pivot(dimension: str, file_name: str, frame: pd.DataFrame, dim_cols: list[str], defs: dict) -> dict:
    """KPIs per dimension value, with share of spend and an index against the file total for each ratio KPI."""
    cols = [c for c in dim_cols if c in frame.columns]
    cmap = column_map(list(frame.columns), defs)
    kpis, unavailable = available_kpis(cmap, defs)
    data = numeric_frame(frame, cmap)
    total_sums = _sums(data, cmap)
    total = kpi_values(total_sums, kpis)
    rows = []
    if cols:
        for keys, group in data.groupby(cols, dropna=False, sort=False):
            keys = keys if isinstance(keys, tuple) else (keys,)
            values = kpi_values(_sums(group, cmap), kpis)
            label = " | ".join(str(k).strip() for k in keys if str(k).strip())
            row = {"dimension": dimension, "value": label or "(blank)",
                   "keys": {c: str(k).strip() for c, k in zip(cols, keys)}, "row_count": int(len(group)), **values}
            if LI_NAME in group.columns:
                names = sorted({str(n).strip() for n in group[LI_NAME] if str(n).strip()})
                row["line_items"] = names if len(names) <= 3 else [f"{len(names)} line items"]
            for share, std in (("share_of_spend", "spend"), ("share_of_impressions", "impressions")):
                if std in cmap and total_sums.get(std):
                    row[share] = round(values[std] / total_sums[std], 4) if values.get(std) is not None else None
            index = {}
            for kpi in kpis:
                if kpi["kind"] != "ratio" or values.get(kpi["key"]) in (None, 0) or not total.get(kpi["key"]):
                    continue
                ratio = values[kpi["key"]] / total[kpi["key"]]
                index[kpi["key"]] = round(1 / ratio if kpi["direction"] == "lower_is_better" else ratio, 3)
            row["index_vs_total"] = index
            rows.append(row)
    rows.sort(key=lambda r: -(r.get("spend") or 0))
    return {"dimension": dimension, "file_name": file_name, "group_by": cols, "kpis": [k["key"] for k in kpis],
            "unavailable_kpis": [{"key": k["key"], "missing": k["missing"]} for k in unavailable],
            "total": total, "rows": rows,
            "note": "index_vs_total > 1 means better than the file total for that KPI (direction aware)"}


def line_item_pivot(frame: pd.DataFrame, defs: dict) -> list[dict]:
    """Totals per insertion order and line item (to date)."""
    cmap = column_map(list(frame.columns), defs)
    kpis, _ = available_kpis(cmap, defs)
    data = numeric_frame(frame, cmap)
    keys = [c for c in (IO_ID, IO_NAME, LI_ID, LI_NAME) if c in data.columns]
    out = []
    for key_values, group in data.groupby(keys, dropna=False, sort=False):
        key_values = key_values if isinstance(key_values, tuple) else (key_values,)
        ident = dict(zip(keys, key_values))
        out.append({"io_id": _id(ident.get(IO_ID, "")), "io_name": str(ident.get(IO_NAME, "")).strip(),
                    "line_item_id": _id(ident.get(LI_ID, "")), "line_item": str(ident.get(LI_NAME, "")).strip(),
                    "days": int(group["Date"].nunique()) if "Date" in group.columns else None,
                    **kpi_values(_sums(group, cmap), kpis)})
    return out


def daily_pivot(frame: pd.DataFrame, defs: dict, by_line_item: bool = False) -> list[dict]:
    """Totals per day (campaign), or per day and line item."""
    if "Date" not in frame.columns:
        return []
    cmap = column_map(list(frame.columns), defs)
    kpis, _ = available_kpis(cmap, defs)
    data = numeric_frame(frame, cmap)
    data["__date"] = pd.to_datetime(data["Date"].astype(str).str.replace("/", "-"), errors="coerce").dt.date
    keys = ["__date"] + ([LI_ID] if by_line_item and LI_ID in data.columns else [])
    out = []
    for key_values, group in data.groupby(keys, sort=True):
        key_values = key_values if isinstance(key_values, tuple) else (key_values,)
        row = {"date": key_values[0].isoformat()}
        if by_line_item and len(key_values) > 1:
            row["line_item_id"] = _id(key_values[1])
        sums = _sums(group, cmap)
        row.update(kpi_values(sums, kpis))
        if by_line_item:
            row["sums"] = sums   # raw column sums, so a trailing window can recompute ratios exactly
        out.append(row)
    return out


def to_csv(records: list[dict]) -> bytes:
    if not records:
        return b""
    flat = []
    for r in records:
        flat.append({k: (", ".join(map(str, v)) if isinstance(v, list) else
                         (";".join(f"{a}={b}" for a, b in v.items()) if isinstance(v, dict) else v))
                     for k, v in r.items()})
    columns: list[str] = []
    for r in flat:
        for k in r:
            if k not in columns:
                columns.append(k)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns)
    writer.writeheader()
    writer.writerows(flat)
    return buf.getvalue().encode("utf-8")


HIGHLIGHT_KPIS = ("cpm", "ctr", "viewability", "vcr", "cpcv", "vcpm", "cpa", "cvr")


def dimension_highlights(pivots: dict[str, dict], min_share: float = 0.03) -> list[dict]:
    """Best and worst value per dimension and KPI (index against the file total), among values with at least
    min_share of the file's spend. A KPI is listed only when best and worst differ by 5% or more."""
    out = []
    for dimension, pivot in pivots.items():
        rows = [r for r in pivot["rows"] if (r.get("share_of_spend") or 0) >= min_share]
        for kpi in HIGHLIGHT_KPIS:
            scored = [r for r in rows if kpi in r.get("index_vs_total", {})]
            if len(scored) < 2:
                continue
            scored.sort(key=lambda r: r["index_vs_total"][kpi])
            worst, best = scored[0], scored[-1]
            if best["index_vs_total"][kpi] - worst["index_vs_total"][kpi] < 0.05:
                continue
            for tag, r in (("best", best), ("worst", worst)):
                out.append({"dimension": dimension, "kpi": kpi, "rank": tag, "value": r["value"],
                            "kpi_value": r.get(kpi), "file_total": pivot["total"].get(kpi),
                            "index_vs_total": r["index_vs_total"][kpi], "share_of_spend": r.get("share_of_spend")})
    return out
