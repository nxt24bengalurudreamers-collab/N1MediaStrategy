"""Roll up one checklist run into <run folder>/00_run_summary.xlsx.

Usage (from the repository root):
    python releaseChecklist/tools/summarize_run.py releaseChecklist/runs/2026-12-11_1530_IST_v1-demo

Reads the Status and Comment that reviewers typed into each domain workbook of the run and writes:
    Overview     one row per domain: counts by status, open P0 and P1, readiness %, release signal
    Open items   every in-scope check that is not Complete or Not applicable, P0 first
    Review gaps  Complete or Not applicable rows with no Comment (evidence or reason missing)
The domain workbooks are only read, never changed. Re-run after any edit to refresh the roll-up.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from new_run import DEFAULT_READY_THRESHOLD, GATES, IST, PRIORITIES, STATUS_COLOURS, STATUSES

FONT = "Arial"
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
INPUT_FILL = PatternFill("solid", fgColor="FFF9E6")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
PRIO_RANK = {p: i for i, p in enumerate(PRIORITIES)}


def font(bold=False, color="000000", size=10, italic=False):
    return Font(name=FONT, bold=bold, color=color, size=size, italic=italic)


def header(ws, row: int, titles: list[str], widths: list[int] | None = None) -> None:
    for j, t in enumerate(titles, 1):
        c = ws.cell(row, j, t)
        c.font = font(True, "FFFFFF")
        c.fill = HEAD_FILL
        c.border = BOX
        c.alignment = Alignment(wrap_text=True, vertical="center")
        if widths:
            ws.column_dimensions[c.column_letter].width = widths[j - 1]


def read_domain(path: Path) -> dict:
    wb = load_workbook(path)  # formulas, not cached values: In scope is recomputed below
    summary, ws = wb["Summary"], wb["Checklist"]
    gate = str(summary["B5"].value or "").strip()
    if gate not in GATES:
        raise SystemExit(f"{path.name}: Summary!B5 target gate '{gate}' is not one of {GATES}")
    domain = str(summary["B4"].value or path.stem)
    items = []
    for r in range(2, ws.max_row + 1):
        cid = ws.cell(r, 1).value
        if not cid:
            continue
        prio, item_gate = ws.cell(r, 5).value, ws.cell(r, 6).value
        status = (ws.cell(r, 10).value or "").strip()
        if status and status not in STATUSES:
            raise SystemExit(f"{path.name} {cid}: unknown status '{status}'")
        in_scope = item_gate in GATES and GATES.index(item_gate) <= GATES.index(gate)
        items.append({"id": cid, "domain": domain, "section": ws.cell(r, 2).value, "check": ws.cell(r, 3).value,
                      "priority": prio, "gate": item_gate, "owner": ws.cell(r, 7).value, "status": status,
                      "comment": (ws.cell(r, 11).value or "").strip(), "in_scope": in_scope})
    info = {k: summary[f"B{row}"].value for k, row in
            (("run_id", 3), ("started", 6), ("branch", 7), ("commit", 8), ("assessor", 9), ("release", 10))}
    return {"file": path.name, "domain": domain, "gate": gate, "items": items, "info": info}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_folder", type=Path)
    args = ap.parse_args()
    files = sorted(args.run_folder.glob("[0-9][0-9]_*.xlsx"))
    files = [f for f in files if f.name != "00_run_summary.xlsx"]
    if not files:
        raise SystemExit(f"No domain workbooks in {args.run_folder}")
    domains = [read_domain(f) for f in files]
    info = domains[0]["info"]

    wb = Workbook()
    ov = wb.active
    ov.title = "Overview"
    ov.sheet_view.showGridLines = False
    ov["A1"] = "Release readiness - run roll-up"
    ov["A1"].font = font(True, size=14)
    meta = [("Run ID", info["run_id"]), ("Run started", info["started"]), ("Git branch", info["branch"]),
            ("Git commit", info["commit"]), ("Assessed by", info["assessor"]), ("Release / version", info["release"]),
            ("Roll-up generated", datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")),
            ("Ready threshold (readiness %)", DEFAULT_READY_THRESHOLD)]
    for i, (k, v) in enumerate(meta, start=3):
        ov.cell(i, 1, k).font = font(True)
        ov.cell(i, 2, v).font = font()
    ov["B10"].font = font(color="0000FF")
    ov["B10"].fill = INPUT_FILL
    ov["B10"].number_format = "0%"
    ov["C10"] = "Input. Counts below are values read from the domain workbooks; re-run summarize_run.py after edits."
    ov["C10"].font = font(italic=True, color="595959", size=9)

    cols = ["Domain", "File", "Target gate", "In scope", *STATUSES, "Not assessed", "Open P0", "Open P1",
            "Readiness %", "Release signal"]
    widths = [40, 42, 11, 9, 10, 11, 11, 11, 11, 9, 9, 11, 24]
    top = 12
    header(ov, top, cols, widths)
    r = top
    for d in domains:
        r += 1
        scoped = [i for i in d["items"] if i["in_scope"]]
        counts = {s: sum(1 for i in scoped if i["status"] == s) for s in STATUSES}
        blank = sum(1 for i in scoped if not i["status"])
        open_p = {p: sum(1 for i in scoped if i["priority"] == p and i["status"] not in ("Complete", "Not applicable"))
                  for p in ("P0", "P1")}
        row = [d["domain"], d["file"], d["gate"], len(scoped), *counts.values(), blank, open_p["P0"], open_p["P1"]]
        for j, v in enumerate(row, 1):
            c = ov.cell(r, j, v)
            c.font = font()
            c.border = BOX
        ov.cell(r, 12, f"=IF(D{r}-H{r}=0,0,E{r}/(D{r}-H{r}))").number_format = "0%"
        ov.cell(r, 13, f'=IF(D{r}=0,"NO CHECKS IN SCOPE",IF(J{r}>0,"BLOCKED",IF(I{r}>0,"ASSESSMENT INCOMPLETE",'
                       f'IF(L{r}>=$B$10,"READY","AT RISK"))))')
        for j in (12, 13):
            ov.cell(r, j).border = BOX
            ov.cell(r, j).font = font(True)
    first, last = top + 1, r
    r += 1
    ov.cell(r, 1, "All domains").font = font(True)
    for j, col in enumerate("DEFGHIJK", start=4):
        ov.cell(r, j, f"=SUM({col}{first}:{col}{last})").font = font(True)
    ov.cell(r, 12, f"=IF(D{r}-H{r}=0,0,E{r}/(D{r}-H{r}))").number_format = "0%"
    ov.cell(r, 13, f'=IF(D{r}=0,"NO CHECKS IN SCOPE",IF(J{r}>0,"BLOCKED",IF(I{r}>0,"ASSESSMENT INCOMPLETE",'
                   f'IF(L{r}>=$B$10,"READY","AT RISK"))))')
    for j in range(1, 14):
        ov.cell(r, j).border = BOX
        ov.cell(r, j).font = font(True)
    sig = f"M{first}:M{r}"
    ov.conditional_formatting.add(sig, CellIsRule(operator="equal", formula=['"READY"'],
                                                  fill=PatternFill("solid", fgColor="C6EFCE")))
    ov.conditional_formatting.add(sig, CellIsRule(operator="equal", formula=['"BLOCKED"'],
                                                  fill=PatternFill("solid", fgColor="FFC7CE")))
    ov.conditional_formatting.add(sig, FormulaRule(formula=[f'AND(M{first}<>"READY",M{first}<>"BLOCKED")'],
                                                   fill=PatternFill("solid", fgColor="FFEB9C")))
    ov.freeze_panes = f"B{top + 1}"

    op = wb.create_sheet("Open items")
    header(op, 1, ["ID", "Domain", "Section", "Check", "Priority", "Gate", "Owner", "Status", "Comment"],
           [10, 34, 22, 44, 9, 11, 22, 18, 60])
    open_items = [i for d in domains for i in d["items"]
                  if i["in_scope"] and i["status"] not in ("Complete", "Not applicable")]
    open_items.sort(key=lambda i: (PRIO_RANK.get(i["priority"], 9), i["id"]))
    for n, i in enumerate(open_items, start=2):
        vals = [i["id"], i["domain"], i["section"], i["check"], i["priority"], i["gate"], i["owner"],
                i["status"] or "Not assessed", i["comment"]]
        for j, v in enumerate(vals, 1):
            c = op.cell(n, j, v)
            c.font = font()
            c.border = BOX
            c.alignment = Alignment(wrap_text=True, vertical="top")
        colour = STATUS_COLOURS.get(i["status"])
        if colour:
            op.cell(n, 8).fill = PatternFill("solid", fgColor=colour)
    op.freeze_panes = "B2"
    op.auto_filter.ref = f"A1:I{max(len(open_items) + 1, 2)}"

    gp = wb.create_sheet("Review gaps")
    header(gp, 1, ["ID", "Domain", "Check", "Status", "Gap"], [10, 34, 44, 18, 60])
    gaps = [i for d in domains for i in d["items"]
            if i["in_scope"] and i["status"] in ("Complete", "Not applicable") and not i["comment"]]
    for n, i in enumerate(gaps, start=2):
        gap = "Evidence location missing" if i["status"] == "Complete" else "Reason for Not applicable missing"
        for j, v in enumerate([i["id"], i["domain"], i["check"], i["status"], gap], 1):
            c = gp.cell(n, j, v)
            c.font = font()
            c.border = BOX
            c.alignment = Alignment(wrap_text=True, vertical="top")

    wb.calculation.fullCalcOnLoad = True
    out = args.run_folder / "00_run_summary.xlsx"
    wb.save(out)
    total_scope = sum(1 for d in domains for i in d["items"] if i["in_scope"])
    print(f"Wrote {out}: {len(domains)} domains, {total_scope} checks in scope, "
          f"{len(open_items)} open, {len(gaps)} review gaps")


if __name__ == "__main__":
    sys.exit(main())
