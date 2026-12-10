"""Brute-force KPI engine for the optimization campaign folder (decisions D-052 and D-053).

For every DataFrame in the folder and every metric in config/kpi_catalogue.json whose columns exist, it computes the
campaign total and one row per group of each grouping column the file has. Ratios come from summed numerators and
denominators, never from averaged ratios. A missing breakdown is reported with dimension "all".

It also builds the balanced view for the model: campaign totals plus the top groups per dimension (doc section 4).
No LLM is called here. The numbers come from code only.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd

from platform_svc.common.settings import PROJECT_ROOT

ALL = "all"
OTHER = "other"
DATE_COLUMN = "date"
LINE_COLUMN = "line_item"


def catalogue_path() -> Path:
    value = os.environ.get("KPI_CATALOGUE_FILE")
    if value:
        path = Path(value)
        return path if path.is_absolute() else PROJECT_ROOT / path
    return PROJECT_ROOT / "optimization_svc" / "config" / "kpi_catalogue.json"


def normalise(name) -> str:
    return " ".join(str(name).replace("﻿", "").strip().lower().split())


def _validate(data: dict) -> None:
    if data.get("schema_version") != "kpi_catalogue.v1":
        raise ValueError("kpi catalogue schema_version must be kpi_catalogue.v1")
    fields = data["fields"]
    keys = set()
    for metric in data["metrics"]:
        if metric["key"] in keys:
            raise ValueError(f"duplicate metric key {metric['key']}")
        keys.add(metric["key"])
        used = [metric["field"]] if metric["kind"] == "cumulative" else [metric["numerator"], metric["denominator"]]
        for field in used:
            if field not in fields:
                raise ValueError(f"metric {metric['key']} uses unknown field {field}")
    for name, spec in data["objectives"].items():
        for key in spec["suggested_metrics"]:
            if key not in keys:
                raise ValueError(f"objective {name} suggests unknown metric {key}")


@lru_cache(maxsize=4)
def _load(path_text: str) -> dict:
    data = json.loads(Path(path_text).read_text(encoding="utf-8"))
    _validate(data)
    return data


def load_catalogue() -> dict:
    """The catalogue. The result is shared: callers must not change it."""
    return _load(str(catalogue_path()))


def resolve_fields(columns: list[str], cat: dict) -> dict[str, str]:
    """Logical field -> the column name in this file (first candidate found, ignoring case and spaces)."""
    lookup = {normalise(c): c for c in columns}
    found: dict[str, str] = {}
    for field, candidates in cat["fields"].items():
        for candidate in candidates:
            if normalise(candidate) in lookup:
                found[field] = lookup[normalise(candidate)]
                break
    return found


def resolve_dimensions(columns: list[str], cat: dict) -> dict[str, str]:
    lookup = {normalise(c): c for c in columns}
    found: dict[str, str] = {}
    for key, candidates in cat["dimensions"].items():
        for candidate in candidates:
            if normalise(candidate) in lookup:
                found[key] = lookup[normalise(candidate)]
                break
    return found


def file_role(columns: list[str], cat: dict) -> str:
    present = {normalise(c) for c in columns}
    for rule in cat["file_roles"]:
        if all(normalise(c) in present for c in rule["requires"]):
            return rule["role"]
    return "other"


def objective_key(brief_objective: str | None, cat: dict) -> str | None:
    if not brief_objective:
        return None
    text = normalise(brief_objective).replace("-", " ")
    for key, spec in cat["objectives"].items():
        names = {normalise(key), normalise(key).replace("_", " ")} | {normalise(a) for a in spec["aliases"]}
        if text in names or text.replace(" ", "_") in names:
            return key
    return None


def to_number(series: pd.Series) -> pd.Series:
    cleaned = (series.astype(str).str.replace(",", "", regex=False).str.replace("%", "", regex=False)
               .str.strip().replace({"": None, "-": None, "nan": None, "None": None}))
    return pd.to_numeric(cleaned, errors="coerce").fillna(0.0)


def _prepare(df: pd.DataFrame, fields: dict[str, str], dims: dict[str, str]) -> pd.DataFrame:
    work = pd.DataFrame(index=df.index)
    for field, column in fields.items():
        work[field] = to_number(df[column])
    for key, column in dims.items():
        work[key] = df[column].astype(str).str.strip()
    if "Date" in df.columns:
        work[DATE_COLUMN] = pd.to_datetime(df["Date"], errors="coerce")
    if "Line Item ID" in df.columns:
        work[LINE_COLUMN] = df["Line Item ID"].astype(str).str.strip()
    return work


def _row(metric: dict, file_name: str, role: str, dim_key: str, dim_value: str, numerator, denominator,
         scale: float, row_count: int) -> dict:
    if denominator is None:
        value = None if numerator is None else round(float(numerator) * scale, 6)
    else:
        value = None if not denominator else round(float(numerator) / float(denominator) * scale, 6)
    return {"metric_key": metric["key"], "file_name": file_name, "file_role": role, "dimension_key": dim_key,
            "dimension_value": dim_value, "numerator": None if numerator is None else round(float(numerator), 6),
            "denominator": None if denominator is None else round(float(denominator), 6), "metric_value": value,
            "row_count": int(row_count), "is_default_all": dim_key == ALL, "in_llm_view": False}


def _availability(metric: dict, file_name: str, status: str, missing: list[str], suggested: bool) -> dict:
    return {"metric_key": metric["key"], "file_name": file_name, "status": status, "missing_fields": missing,
            "suggested_for_objective": suggested}


def compute_file(file_name: str, df: pd.DataFrame, cat: dict, objective: str | None) -> tuple[list[dict], list[dict]]:
    """All computable metrics for one file. Returns (rows, availability)."""
    columns = [str(c) for c in df.columns]
    fields = resolve_fields(columns, cat)
    dims = resolve_dimensions(columns, cat)
    role = file_role(columns, cat)
    work = _prepare(df, fields, dims)
    limit = cat["limits"]["groups_stored_per_dimension"]
    rows: list[dict] = []
    availability: list[dict] = []
    for metric in cat["metrics"]:
        suggested = objective is not None and (objective in metric["objectives"] or "*" in metric["objectives"])
        if metric["kind"] == "cumulative":
            needed = [metric["field"]]
            missing = [f for f in needed if f not in fields] + ([] if DATE_COLUMN in work and LINE_COLUMN in work
                                                                  else ["date", "line_item"])
        else:
            needed = [metric["numerator"], metric["denominator"]]
            missing = [f for f in needed if f not in fields]
        if missing:
            availability.append(_availability(metric, file_name, "missing_columns", missing, suggested))
            continue
        if metric["kind"] == "cumulative":
            latest = work.dropna(subset=[DATE_COLUMN]).sort_values(DATE_COLUMN).groupby(LINE_COLUMN)[metric["field"]].last()
            total = float(latest.sum())
            rows.append(_row(metric, file_name, role, ALL, ALL, total, None, metric["scale"], len(work)))
            availability.append(_availability(metric, file_name, "computed", [], suggested))
            continue
        num, den = metric["numerator"], metric["denominator"]
        total_num, total_den = float(work[num].sum()), float(work[den].sum())
        if total_den == 0:
            availability.append(_availability(metric, file_name, "zero_denominator", [den], suggested))
            continue
        rows.append(_row(metric, file_name, role, ALL, ALL, total_num, total_den, metric["scale"], len(work)))
        for dim_key in dims:
            grouped = work.groupby(dim_key)[[num, den]].sum()
            grouped = grouped[grouped[den] > 0].sort_values(den, ascending=False)
            for value, rec in grouped.head(limit).iterrows():
                count = int((work[dim_key] == value).sum())
                rows.append(_row(metric, file_name, role, dim_key, str(value), rec[num], rec[den], metric["scale"], count))
            if len(grouped) > limit:
                rest = grouped.iloc[limit:].sum()
                rows.append(_row(metric, file_name, role, dim_key, OTHER, rest[num], rest[den], metric["scale"],
                                 len(grouped) - limit))
        availability.append(_availability(metric, file_name, "computed", [], suggested))
    return rows, availability


def build_table(table_id: str, files: dict[str, dict], cat: dict, objective: str | None) -> dict:
    """Brute-force table over every file.

    files: file name -> {"df": DataFrame}. Returns rows (with kpi_row_id), availability and the balanced view.
    """
    rows: list[dict] = []
    availability: list[dict] = []
    for name, item in files.items():
        file_rows, file_avail = compute_file(name, item["df"], cat, objective)
        rows.extend(file_rows)
        availability.extend(file_avail)
    for index, row in enumerate(rows, start=1):
        row["kpi_row_id"] = f"{table_id}-{index:05d}"
    view = build_llm_view(rows, availability, cat, objective)
    return {"rows": rows, "availability": availability, "view": view}


def build_llm_view(rows: list[dict], availability: list[dict], cat: dict, objective: str | None) -> dict:
    """The balanced view the model receives: campaign totals (best file by role priority) and the top groups per
    dimension from each file. Marks the rows it includes (in_llm_view)."""
    priority = {role: i for i, role in enumerate(cat["role_priority"])}
    top_n = cat["limits"]["groups_in_llm_view_per_dimension"]
    best_total: dict[str, dict] = {}
    for row in rows:
        if row["dimension_key"] != ALL:
            continue
        current = best_total.get(row["metric_key"])
        if current is None or priority.get(row["file_role"], 99) < priority.get(current["file_role"], 99):
            best_total[row["metric_key"]] = row
    selected = list(best_total.values())
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        if row["dimension_key"] in (ALL, OTHER):
            continue
        groups.setdefault((row["metric_key"], row["file_name"], row["dimension_key"]), []).append(row)
    for members in groups.values():
        members.sort(key=lambda r: -(r["denominator"] or 0))
        selected.extend(members[:top_n])
    for row in rows:
        row["in_llm_view"] = any(row is s for s in selected)
    columns = ["kpi_row_id", "metric", "file", "dimension", "value", "numerator", "denominator", "rows_used"]
    lines = []
    for row in sorted(selected, key=lambda r: (r["metric_key"], r["file_name"], r["dimension_key"],
                                               -(r["denominator"] or 0))):
        value = row["metric_value"]
        lines.append([row["kpi_row_id"], row["metric_key"], row["file_name"],
                      "all" if row["dimension_key"] == ALL else f"{row['dimension_key']}={row['dimension_value']}",
                      None if value is None else round(value, 4), row["numerator"], row["denominator"],
                      row["row_count"]])
    computed = sorted({r["metric_key"] for r in rows if r["dimension_key"] == ALL})
    metrics = []
    for metric in cat["metrics"]:
        key = metric["key"]
        missing = sorted({f for a in availability if a["metric_key"] == key and a["status"] != "computed"
                          for f in a["missing_fields"]})
        metrics.append({"metric": key, "label": metric["label"], "formula": metric["formula"],
                        "direction": metric["direction"], "computed": key in computed,
                        "suggested_for_objective": bool(objective and (objective in metric["objectives"]
                                                                       or "*" in metric["objectives"])),
                        "missing_fields": missing if key not in computed else []})
    suggested = cat["objectives"].get(objective, {}).get("suggested_metrics", []) if objective else []
    return {"objective": objective, "suggested_metrics": suggested, "metrics": metrics,
            "columns": columns, "rows": lines,
            "dimension_policy": (f"Campaign totals, then the top {top_n} groups by denominator per dimension and file. "
                                 "'all' means the file has no such breakdown.")}
