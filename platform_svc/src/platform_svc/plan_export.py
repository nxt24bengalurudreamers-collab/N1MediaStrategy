"""Excel export helper for the final plan (12 section 7.4; decision D-038). Uses openpyxl only."""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1F2A44")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=13)


def _write_table(ws, start_row: int, headers: list[str], rows: list[list]) -> int:
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for r, row in enumerate(rows, start=start_row + 1):
        for col, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=col, value=value)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(value, float):
                cell.number_format = "#,##0.00"
    return start_row + len(rows) + 2


def _autosize(ws, max_width: int = 60) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is not None:
                widths[cell.column] = max(widths.get(cell.column, 0), min(len(str(cell.value)), max_width))
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = max(12, width + 2)


def build_workbook(sheets: list[dict], meta: dict) -> bytes:
    """sheets: [{name, title, blocks: [{headers, rows, heading}]}]. meta: run and approval details for the last sheet."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet in sheets:
        ws = wb.create_sheet(title=sheet["name"][:31])
        ws.cell(row=1, column=1, value=sheet["title"]).font = TITLE_FONT
        row = 3
        for block in sheet["blocks"]:
            if block.get("heading"):
                ws.cell(row=row, column=1, value=block["heading"]).font = Font(bold=True)
                row += 1
            row = _write_table(ws, row, block["headers"], block["rows"])
        _autosize(ws)
        ws.freeze_panes = "A3"
    approval = wb.create_sheet(title="Approval")
    approval.cell(row=1, column=1, value="Approval record").font = TITLE_FONT
    _write_table(approval, 3, ["Field", "Value"], [[k, str(v)] for k, v in meta.items()])
    _autosize(approval)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
