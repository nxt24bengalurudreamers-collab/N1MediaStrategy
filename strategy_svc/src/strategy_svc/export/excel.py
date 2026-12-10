"""Approved strategy workbook (decision D-064; doc/data/strategy_brief_refinement_v1.md section 7).

A brief with N worksheets gives N + 2 worksheets: the original sheets with the changed cells (new value, yellow
fill, comment with the original value) and two reasoning columns, then "AI Insertion Order Matrix" and "AI Line Items".
"""
from __future__ import annotations

import io
from collections import defaultdict

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from platform_svc.common.settings import get_settings
from platform_svc.common.store import ObjectStore

CHANGED = PatternFill("solid", fgColor="FFF2CC")
HEAD = PatternFill("solid", fgColor="1F3864")
SUB = PatternFill("solid", fgColor="DAE8FC")
TOTAL = PatternFill("solid", fgColor="EDEDED")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
PCT = '0.00"%"'
MONEY = "#,##0.00"
MATRIX_SHEET = "AI Insertion Order Matrix"
LINES_SHEET = "AI Line Items"


def _head(cell, text):
    cell.value = text
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = HEAD
    cell.alignment = WRAP
    cell.border = BOX


def _put(ws, row, col, value, fmt=None, fill=None, bold=False, wrap=False):
    cell = ws.cell(row=row, column=col, value=value)
    cell.border = BOX
    if fmt:
        cell.number_format = fmt
    if fill:
        cell.fill = fill
    if bold:
        cell.font = Font(bold=True)
    if wrap:
        cell.alignment = WRAP
    return cell


def _text(value) -> str:
    if isinstance(value, list):
        return "\n".join(f"- {_text(v)}" for v in value)
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_text(v)}" for k, v in value.items())
    return "" if value is None else str(value)


def _refine_sheets(wb, plan: dict, version: int) -> None:
    by_sheet: dict[str, list[dict]] = defaultdict(list)
    for change in plan["refined_brief"]["cell_changes"]:
        by_sheet[change["sheet"]].append(change)
    for sheet, changes in by_sheet.items():
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        old_col, why_col = ws.max_column + 1, ws.max_column + 2
        _head(ws.cell(row=1, column=old_col), "AI: original value")
        _head(ws.cell(row=1, column=why_col), "AI: why this changed")
        ws.column_dimensions[get_column_letter(old_col)].width = 22
        ws.column_dimensions[get_column_letter(why_col)].width = 80
        by_row: dict[int, list[dict]] = defaultdict(list)
        for change in changes:
            cell = ws[change["cell"]]
            cell.value = change["new_value"]
            cell.fill = CHANGED
            cell.comment = Comment(f"Original value: {change['old_value']}\nChanged by the AI plan v{version}.",
                                   "Media Strategy Engine")
            by_row[cell.row].append(change)
        for row, items in by_row.items():
            several = len(items) > 1
            ws.cell(row=row, column=old_col, value="\n".join(
                f"{c['cell']}: {c['old_value']}" if several else str(c["old_value"]) for c in items)).alignment = WRAP
            ws.cell(row=row, column=why_col, value="\n\n".join(
                f"{c['cell']}: {c['reasoning']}" if several else c["reasoning"] for c in items)).alignment = WRAP


def _matrix_table(ws, row: int, title: str, values: dict, rows_total: dict, cols_total: dict, grand, fmt,
                  channels, stages) -> int:
    ws.cell(row=row, column=1, value=title).font = Font(bold=True, size=12)
    row += 1
    _head(ws.cell(row=row, column=1), "Channel / funnel stage")
    for j, s in enumerate(stages, start=2):
        _head(ws.cell(row=row, column=j), s.title())
    _head(ws.cell(row=row, column=len(stages) + 2), "Total")
    for c in channels:
        row += 1
        _put(ws, row, 1, c.title(), bold=True, fill=SUB)
        for j, s in enumerate(stages, start=2):
            _put(ws, row, j, values[c][s], fmt)
        _put(ws, row, len(stages) + 2, rows_total[c], fmt, TOTAL, bold=True)
    row += 1
    _put(ws, row, 1, "Total", bold=True, fill=TOTAL)
    for j, s in enumerate(stages, start=2):
        _put(ws, row, j, cols_total[s], fmt, TOTAL, bold=True)
    _put(ws, row, len(stages) + 2, grand, fmt, TOTAL, bold=True)
    return row + 2


def _matrix_sheet(wb, plan: dict, meta: dict) -> None:
    ws = wb.create_sheet(MATRIX_SHEET)
    m = plan["matrix"]
    channels, stages = m["channels"], m["stages"]
    currency = plan["budget"].get("currency") or ""
    version = plan["plan_meta"]["version"]
    ws.cell(row=1, column=1, value=f"Insertion order matrix: {plan['campaign'].get('brand') or ''}").font = Font(bold=True, size=14)
    info = [("Run", meta.get("run_id")), ("Plan version", f"v{version}"), ("Approved by", meta.get("approved_by")),
            ("Approved at (UTC)", meta.get("approved_at")), ("Approval id", meta.get("approval_id")),
            ("Plan sha256", meta.get("plan_sha256")),
            ("Model", f"{plan['plan_meta']['provider'].get('name')} / {plan['plan_meta']['provider'].get('model')}"),
            ("Total budget", f"{plan['budget']['total']:,.2f} {currency} (brief cell {plan['budget'].get('source_cell')})"),
            ("Note", "AI never writes to a media platform. This plan is applied by people after approval.")]
    row = 2
    for label, value in info:
        _put(ws, row, 1, label, bold=True)
        ws.cell(row=row, column=2, value=value)
        row += 1
    row += 1

    ws.cell(row=row, column=1, value="Channel split journey (% of total budget)").font = Font(bold=True, size=12)
    row += 1
    for j, text in enumerate(["Channel", "Client brief", "AI proposal (v1)", f"Final (v{version})",
                              "Change vs client (points)"], start=1):
        _head(ws.cell(row=row, column=j), text)
    journey = plan["split_journey"]
    for c in channels:
        row += 1
        _put(ws, row, 1, c.title(), bold=True, fill=SUB)
        _put(ws, row, 2, journey["client"].get(c, 0), PCT)
        _put(ws, row, 3, journey["ai_initial"].get(c, 0), PCT)
        _put(ws, row, 4, journey["current"].get(c, 0), PCT)
        _put(ws, row, 5, round(journey["current"].get(c, 0) - journey["client"].get(c, 0), 2), "+0.00;-0.00;0.00")
    row += 1
    ws.cell(row=row, column=1, value=f"Client split basis: {journey['client'].get('basis', '')}").alignment = WRAP
    row += 2

    row = _matrix_table(ws, row, "Table 1: allocation (% of total budget)", m["pct"], m["row_totals_pct"],
                        m["col_totals_pct"], round(sum(m["row_totals_pct"].values()), 2), PCT, channels, stages)
    row = _matrix_table(ws, row, f"Table 2: budget ({currency})", m["budget"], m["row_totals_budget"],
                        m["col_totals_budget"], round(sum(m["row_totals_budget"].values()), 2), MONEY, channels, stages)

    ws.cell(row=row, column=1, value="Justification for each element").font = Font(bold=True, size=12)
    row += 1
    for j, text in enumerate(["Element", "% of budget", f"Budget ({currency})", "Justification"], start=1):
        _head(ws.cell(row=row, column=j), text)
    for e in plan["matrix_explanations"]:
        row += 1
        fill = TOTAL if e["kind"] != "cell" else None
        _put(ws, row, 1, e["label"], fill=fill, bold=e["kind"] != "cell")
        _put(ws, row, 2, e["pct"], PCT, fill)
        _put(ws, row, 3, e["budget"], MONEY, fill)
        ws.merge_cells(start_row=row, start_column=4, end_row=row, end_column=6)
        _put(ws, row, 4, e["justification"], wrap=True)
        ws.row_dimensions[row].height = 90
    row += 2

    layers = plan["layers"]
    ws.cell(row=row, column=1, value="Why this plan (four layers)").font = Font(bold=True, size=12)
    row += 1
    observed = layers["observed"]
    blocks = [("Observed: brief sheets", ", ".join(f"{s['sheet']} ({s['rows']}x{s['columns']})" for s in observed["sheets"])),
              ("Observed: memory campaigns", f"{', '.join(observed['memory']['campaign_ids']) or 'none'} "
                                             f"({observed['memory']['basis']})"),
              ("Observed: playbook", f"{observed['playbook']['file']}, {observed['playbook']['slides']} slides"),
              ("Analysed", _text(layers["analysed"])),
              ("Proposed", _text(layers["proposed"])),
              ("Justified", _text(layers["justified"])),
              ("Projected (assumption-based, not observed)", _text(plan.get("projections")))]
    for label, value in blocks:
        _put(ws, row, 1, label, bold=True, wrap=True)
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
        _put(ws, row, 2, value, wrap=True)
        ws.row_dimensions[row].height = 75
        row += 1
    widths = [30, 16, 18, 22, 22, 40]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _lines_sheet(wb, plan: dict) -> None:
    ws = wb.create_sheet(LINES_SHEET)
    currency = plan["budget"].get("currency") or ""
    headers = ["Line item ID", "Insertion order ID", "Channel", "Funnel stage", "Line item", "Geography", "Device",
               "Creative", "Share of IO", f"Budget ({currency})", "KPI", "Justification"]
    widths = [24, 28, 14, 15, 30, 28, 22, 30, 12, 16, 16, 80]
    for j, (text, w) in enumerate(zip(headers, widths), start=1):
        _head(ws.cell(row=1, column=j), text)
        ws.column_dimensions[get_column_letter(j)].width = w
    row = 1
    for io in plan["insertion_orders"]:
        for li in io["line_items"]:
            row += 1
            values = [li["line_item_id"], io["io_id"], li["channel"].title(), li["stage"].title(), li["name"],
                      li["geography"], li["device"], li["creative"], li["share_of_io_pct"], li["budget"], li["kpi"],
                      li["justification"]]
            for j, v in enumerate(values, start=1):
                _put(ws, row, j, v, PCT if j == 9 else MONEY if j == 10 else None, wrap=True)
            ws.row_dimensions[row].height = 90
    row += 1
    _put(ws, row, 1, "Total", bold=True, fill=TOTAL)
    _put(ws, row, 10, round(sum(li["budget"] for io in plan["insertion_orders"] for li in io["line_items"]), 2),
         MONEY, TOTAL, bold=True)
    ws.freeze_panes = "B2"


def build_strategy_xlsx(plan: dict, meta: dict, original: bytes | None = None) -> bytes:
    if original is None:
        original = ObjectStore(get_settings()).get(plan["plan_meta"]["source_upload"]["storage_uri"])
    wb = load_workbook(io.BytesIO(original))
    _refine_sheets(wb, plan, plan["plan_meta"]["version"])
    _matrix_sheet(wb, plan, meta)
    _lines_sheet(wb, plan)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
