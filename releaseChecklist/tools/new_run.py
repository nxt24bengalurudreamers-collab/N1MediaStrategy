"""Create a dated run of the release-readiness checklist from the template folder.

Usage (from the repository root):
    python releaseChecklist/tools/new_run.py --label v1-demo --gate Demo
    python releaseChecklist/tools/new_run.py --label pilot-nike --gate Pilot --assessor "A. Planner" --release 1.2.0

What it does:
    1. Creates releaseChecklist/runs/<YYYY-MM-DD_HHMM>_IST_<label>/ (refuses if it already exists).
    2. Copies every template workbook into it and, on the Checklist sheet, adds the columns
       Status (pick list), Comment (free text) and In scope (formula from the run's target gate).
    3. Adds a Summary sheet with run details and live counts by status and priority.
The template folder is never modified.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = Path(__file__).resolve().parents[1]          # releaseChecklist/
REPO = ROOT.parent

GATES = ("Demo", "Pilot", "Production")
STATUSES = ("Complete", "Partially complete", "Incomplete", "Not applicable")
PRIORITIES = ("P0", "P1", "P2", "P3")
TEMPLATE_HEADERS = ["ID", "Section", "Check", "Details (what good looks like)", "Priority", "Gate",
                    "Owner", "Evidence expected", "Reference"]
DEFAULT_READY_THRESHOLD = 0.9   # shown and editable on each Summary sheet

FONT = "Arial"
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
INPUT_FILL = PatternFill("solid", fgColor="FFF9E6")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
STATUS_COLOURS = {"Complete": "C6EFCE", "Partially complete": "FFEB9C",
                  "Incomplete": "FFC7CE", "Not applicable": "E7E6E6"}


def font(bold=False, color="000000", size=10, italic=False):
    return Font(name=FONT, bold=bold, color=color, size=size, italic=italic)


def git(*args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=15)
        return out.stdout.strip() if out.returncode == 0 else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9-]+", "-", text).strip("-")
    if not s:
        raise SystemExit("--label must contain letters or digits")
    return s[:60]


def add_run_columns(ws, n_rows: int) -> None:
    headers = [c.value for c in ws[1][:9]]
    if headers != TEMPLATE_HEADERS:
        raise SystemExit(f"Unexpected template headers in {ws.parent}: {headers}")
    last = n_rows + 1
    for col, (title, width) in zip(("J", "K", "L"), (("Status", 18), ("Comment", 55), ("In scope", 10))):
        c = ws[f"{col}1"]
        c.value = title
        c.font = font(True, "FFFFFF")
        c.fill = HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.border = BOX
        ws.column_dimensions[col].width = width
    gate_list = '{"Demo","Pilot","Production"}'
    for r in range(2, last + 1):
        for col in ("J", "K"):
            c = ws[f"{col}{r}"]
            c.fill = INPUT_FILL
            c.border = BOX
            c.font = font()
            c.alignment = Alignment(wrap_text=True, vertical="top")
        c = ws[f"L{r}"]
        c.value = (f'=IFERROR(IF(MATCH(F{r},{gate_list},0)<=MATCH(Summary!$B$5,{gate_list},0),"Yes","No"),'
                   f'"Check gate")')
        c.font = font(color="595959")
        c.alignment = Alignment(horizontal="center", vertical="top")
        c.border = BOX
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True,
                        showErrorMessage=True, errorTitle="Status",
                        error="Pick Complete, Partially complete, Incomplete or Not applicable (or leave blank).")
    ws.add_data_validation(dv)
    dv.add(f"J2:J{last}")
    for status, colour in STATUS_COLOURS.items():
        ws.conditional_formatting.add(f"J2:J{last}", CellIsRule(operator="equal", formula=[f'"{status}"'],
                                                                fill=PatternFill("solid", fgColor=colour)))
    ws.conditional_formatting.add(f"A2:L{last}", FormulaRule(formula=[f'$L2="No"'], font=Font(color="A6A6A6")))
    ws.auto_filter.ref = f"A1:L{last}"


def add_summary(wb, domain_title: str, n_rows: int, info: dict) -> None:
    ws = wb.create_sheet("Summary", 0)
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDEF", (30, 16, 12, 12, 12, 14)):
        ws.column_dimensions[col].width = w
    ws["A1"] = f"{domain_title} - run summary"
    ws["A1"].font = font(True, size=14)
    rows = [("Run ID", info["run_id"], False), ("Domain", domain_title, False),
            ("Target gate", info["gate"], True), ("Run started (IST)", info["started"], False),
            ("Git branch", info["branch"], False), ("Git commit", info["commit"], False),
            ("Assessed by", info["assessor"], True), ("Release / version", info["release"], True),
            ("Ready threshold (readiness %)", DEFAULT_READY_THRESHOLD, True)]
    for i, (k, v, editable) in enumerate(rows, start=3):
        ws.cell(i, 1, k).font = font(True)
        c = ws.cell(i, 2, v)
        c.font = font(color="0000FF" if editable else "000000")
        if editable:
            c.fill = INPUT_FILL
            c.border = BOX
    ws["B11"].number_format = "0%"
    ws["C5"] = "Pick Demo, Pilot or Production. Checks at or below this gate are in scope."
    ws["C11"] = "Default 90%, set by new_run.py. Edit if the product owner agrees another value."
    for ref in ("C5", "C11"):
        ws[ref].font = font(italic=True, color="595959", size=9)
    dv = DataValidation(type="list", formula1='"Demo,Pilot,Production"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B5")

    last = n_rows + 1
    st, pr, sc = (f"Checklist!$J$2:$J${last}", f"Checklist!$E$2:$E${last}", f"Checklist!$L$2:$L${last}")
    header = ["In-scope checks by status", *PRIORITIES, "Total"]
    for j, h in enumerate(header, 1):
        c = ws.cell(13, j, h)
        c.font = font(True, "FFFFFF")
        c.fill = HEAD_FILL
        c.border = BOX
    labels = [*STATUSES, "Not assessed (blank)", "Total in scope"]
    for i, label in enumerate(labels, start=14):
        ws.cell(i, 1, label).font = font(bold=(label == "Total in scope"))
        ws.cell(i, 1).border = BOX
        if label in STATUS_COLOURS:
            ws.cell(i, 1).fill = PatternFill("solid", fgColor=STATUS_COLOURS[label])
        for j, col in enumerate("BCDE", start=2):
            if label in STATUSES:
                formula = f'=COUNTIFS({st},$A{i},{pr},{col}$13,{sc},"Yes")'
            elif label == "Total in scope":
                formula = f'=COUNTIFS({pr},{col}$13,{sc},"Yes")'
            else:  # not assessed = in scope minus every recognised status
                formula = f"={col}19-SUM({col}14:{col}17)"
            c = ws.cell(i, j, formula)
            c.border = BOX
            c.font = font(bold=(label == "Total in scope"))
        c = ws.cell(i, 6, f"=SUM(B{i}:E{i})")
        c.border = BOX
        c.font = font(True)

    kpis = [("Readiness % (Complete / (in scope - Not applicable))", '=IF(F19-F17=0,0,F14/(F19-F17))', "0%"),
            ("Open P0 (in scope, not Complete or Not applicable)", "=B19-B14-B17", "0"),
            ("Open P1 (in scope, not Complete or Not applicable)", "=C19-C14-C17", "0"),
            ("Not assessed", "=F18", "0"),
            ("Release signal",
             '=IF(F19=0,"NO CHECKS IN SCOPE",IF(B22>0,"BLOCKED",IF(B24>0,"ASSESSMENT INCOMPLETE",'
             'IF(B21>=B11,"READY","AT RISK"))))', "@")]
    for i, (k, v, fmt) in enumerate(kpis, start=21):
        ws.cell(i, 1, k).font = font(True)
        c = ws.cell(i, 2, v)
        c.number_format = fmt
        c.font = font(True)
    ws.conditional_formatting.add("B25", CellIsRule(operator="equal", formula=['"READY"'],
                                                    fill=PatternFill("solid", fgColor="C6EFCE")))
    ws.conditional_formatting.add("B25", CellIsRule(operator="equal", formula=['"BLOCKED"'],
                                                    fill=PatternFill("solid", fgColor="FFC7CE")))
    ws.conditional_formatting.add("B25", FormulaRule(formula=['AND(B25<>"READY",B25<>"BLOCKED")'],
                                                     fill=PatternFill("solid", fgColor="FFEB9C")))
    notes = [
        "How to fill: on the Checklist sheet, set Status and write a Comment for every row where In scope = Yes.",
        "Cells with a light yellow fill and blue text are inputs; everything else is calculated.",
        "Comment says where the evidence is (link, file, ticket), or what is missing, who owns it and by when.",
        "Not applicable needs a reason in Comment. Example: Status 'Partially complete', Comment 'DPA signed for Nike "
        "(Legal ref 2026-114); Target DPA in review, owner Legal, due 2026-12-20'.",
        "Signal rule: BLOCKED if any in-scope P0 is open; ASSESSMENT INCOMPLETE if any in-scope check is blank; "
        "READY if readiness % >= threshold; otherwise AT RISK.",
        "After filling all workbooks, run: python releaseChecklist/tools/summarize_run.py <this run folder>",
    ]
    for i, n in enumerate(notes, start=27):
        ws.cell(i, 1, n).font = font(italic=True, color="404040", size=9)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True, help="Short run name, for example v1-demo or pilot-nike")
    ap.add_argument("--gate", choices=GATES, default="Demo", help="Target release gate (default Demo)")
    ap.add_argument("--assessor", default="", help="Name or role of the person filling the run")
    ap.add_argument("--release", default="", help="Release or version being assessed")
    ap.add_argument("--template", type=Path, default=ROOT / "template")
    ap.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    args = ap.parse_args()

    now = datetime.now(IST)
    run_id = f"{now:%Y-%m-%d_%H%M}_IST_{slug(args.label)}"
    out = args.runs_dir / run_id
    if out.exists():
        raise SystemExit(f"Run folder already exists: {out}")
    templates = sorted(p for p in args.template.glob("[0-9][0-9]_*.xlsx"))
    if not templates:
        raise SystemExit(f"No template workbooks found in {args.template}")

    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    commit = git("rev-parse", "--short", "HEAD")
    if commit != "unknown" and git("status", "--porcelain"):
        commit += " (plus uncommitted changes)"
    info = {"run_id": run_id, "gate": args.gate, "started": now.strftime("%Y-%m-%d %H:%M IST"),
            "branch": branch, "commit": commit, "assessor": args.assessor, "release": args.release}

    out.mkdir(parents=True)
    for tpl in templates:
        wb = load_workbook(tpl)
        if "Checklist" not in wb.sheetnames:
            raise SystemExit(f"{tpl.name} has no 'Checklist' sheet")
        ws = wb["Checklist"]
        n_rows = sum(1 for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value)
        title = str(wb["README"]["A1"].value or tpl.stem).replace(" - release readiness checklist", "")
        add_run_columns(ws, n_rows)
        add_summary(wb, title, n_rows, info)
        wb.active = 0
        wb.calculation.fullCalcOnLoad = True
        wb.save(out / tpl.name)
        print(f"  {tpl.name}: {n_rows} checks")
    print(f"Created run {out} ({len(templates)} workbooks, target gate {args.gate})")


if __name__ == "__main__":
    sys.exit(main())
