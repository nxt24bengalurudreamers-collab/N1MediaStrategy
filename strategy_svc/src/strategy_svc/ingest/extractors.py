"""Text extractors for the media brief, chosen by file type (doc/data/strategy_brief_refinement_v1.md section 2).

Excel: every worksheet becomes one pandas DataFrame (index = Excel row number, columns = Excel column letters), a
cell map and cell-addressed text for the model. PDF and other types are not supported in V1.
"""
from __future__ import annotations

import datetime as dt
import io
from dataclasses import dataclass, field
from pathlib import PurePath

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from platform_svc.common.helpers import ApiError


@dataclass
class SheetExtract:
    name: str
    frame: pd.DataFrame
    cells: dict[str, object]          # "B15" -> value (non-empty cells only)
    n_rows: int
    n_cols: int

    def text(self) -> str:
        lines = [f'### Sheet "{self.name}" ({self.n_rows} rows x {self.n_cols} columns)']
        for row_no, row in self.frame.iterrows():
            parts = [f"{col}{row_no}={_show(v)}" for col, v in row.items() if not _empty(v)]
            if parts:
                lines.append(f"R{row_no}: " + " | ".join(parts))
        return "\n".join(lines)

    def summary(self) -> dict:
        return {"sheet": self.name, "rows": self.n_rows, "columns": self.n_cols, "non_empty_cells": len(self.cells)}


@dataclass
class BriefExtract:
    filename: str
    sheets: list[SheetExtract] = field(default_factory=list)

    def sheet(self, name: str) -> SheetExtract | None:
        return next((s for s in self.sheets if s.name == name), None)

    def cell(self, sheet: str, address: str):
        s = self.sheet(sheet)
        return None if s is None else s.cells.get(address.upper())

    def text(self) -> str:
        return "\n\n".join(s.text() for s in self.sheets)

    def frames(self) -> dict[str, pd.DataFrame]:
        return {s.name: s.frame for s in self.sheets}


def _empty(value) -> bool:
    return value is None or (isinstance(value, float) and pd.isna(value)) or (isinstance(value, str) and not value.strip())


def _plain(value):
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time() else value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip()
    return value


def _show(value) -> str:
    return f'"{value}"' if isinstance(value, str) else str(value)


def extract_excel(filename: str, data: bytes) -> BriefExtract:
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True)
    except Exception as exc:  # openpyxl raises several types for a broken file
        raise ApiError(422, "BRIEF_INVALID", f"the workbook could not be read: {type(exc).__name__}") from exc
    result = BriefExtract(filename=filename)
    for ws in wb.worksheets:
        max_row, max_col = ws.max_row or 0, ws.max_column or 0
        grid, cells = [], {}
        for r in range(1, max_row + 1):
            row = []
            for c in range(1, max_col + 1):
                value = _plain(ws.cell(row=r, column=c).value)
                row.append(None if _empty(value) else value)
                if not _empty(value):
                    cells[f"{get_column_letter(c)}{r}"] = value
            grid.append(row)
        frame = pd.DataFrame(grid, index=range(1, max_row + 1),
                             columns=[get_column_letter(c) for c in range(1, max_col + 1)])
        result.sheets.append(SheetExtract(ws.title, frame, cells, max_row, max_col))
    if not any(s.cells for s in result.sheets):
        raise ApiError(422, "BRIEF_INVALID", "the workbook has no values")
    return result


EXTRACTORS = {".xlsx": extract_excel, ".xlsm": extract_excel}
PLANNED = {".pdf": "PDF briefs are planned for V2"}


def extract(filename: str, data: bytes) -> BriefExtract:
    suffix = PurePath(filename).suffix.lower()
    extractor = EXTRACTORS.get(suffix)
    if extractor is None:
        reason = PLANNED.get(suffix, f"'{suffix or 'no extension'}' is not a supported brief format")
        raise ApiError(422, "UNSUPPORTED_FORMAT", f"{reason}; upload an Excel workbook (.xlsx)")
    return extractor(filename, data)
