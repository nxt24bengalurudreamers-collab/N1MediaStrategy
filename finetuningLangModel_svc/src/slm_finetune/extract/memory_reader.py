"""S1 — read the historical memory table (read-only; owned by strategy_svc).

V1 source: the Excel workbook. Planned: PostgreSQL table strategy_historical_memory with the same columns.
"""
from __future__ import annotations

import pandas as pd

from ..config import PipelineError, Settings


def read_memory(settings: Settings, rules: dict) -> list[dict]:
    if settings.memory_source != "xlsx":
        raise PipelineError("MEMORY_SOURCE_UNSUPPORTED", f"FT_MEMORY_SOURCE '{settings.memory_source}' is planned, not built (V1 reads xlsx)")
    if not settings.memory_file.exists():
        raise PipelineError("MEMORY_SCHEMA_INVALID", f"Memory file not found: {settings.memory_file}")
    df = pd.read_excel(settings.memory_file, sheet_name=settings.memory_sheet)
    missing = [c for c in rules["required_source_columns"] if c not in df.columns]
    if missing:
        raise PipelineError("MEMORY_SCHEMA_INVALID", f"Missing columns: {', '.join(missing)}")
    df = df.where(pd.notna(df), None)
    rows = df.to_dict(orient="records")
    for index, row in enumerate(rows, start=2):  # Excel row number (row 1 is the header)
        row["_row_no"] = index
    return rows
