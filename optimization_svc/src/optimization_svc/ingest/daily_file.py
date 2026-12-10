"""DV360 Standard Daily Line Item file: parser (doc/data/08 section 2; decision D-036).

The file ends with a report footer (Report Time, Date Range, Group By, notes). Only rows whose Date is a real date
are read, so the footer is skipped and counted. Headers are matched by name, never by position. A line item may
appear once per date: a repeat is rejected with DATA_INVALID.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re

from platform_svc.common.helpers import ApiError

_DATE = re.compile(r"^(\d{4})[/-](\d{2})[/-](\d{2})$")
REQUIRED = {
    "date": "Date",
    "li_id": "Line Item ID",
    "li_name": "Line Item",
    "li_type": "Line Item Type",
    "impressions": "Impressions",
    "clicks": "Clicks",
    "conversions": "Total Conversions",
    "cost": "Total Media Cost (Advertiser Currency)",
    "revenue": "Revenue (Adv Currency)",
}
OPTIONAL = {
    "viewable": "Active View: Viewable Impressions",
    "measurable": "Active View: Measurable Impressions",
    "starts": "Starts (Video)",
    "completes": "Complete Views (Video)",
}
NUMERIC = ("impressions", "clicks", "conversions", "cost", "revenue", "viewable", "measurable", "starts", "completes")


def _num(value: str) -> float:
    cleaned = (value or "").replace(",", "").replace("%", "").strip()
    if cleaned in ("", "-"):
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        raise ApiError(422, "DATA_INVALID", "a numeric cell is not a number") from None


def parse_daily(data: bytes) -> dict:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ApiError(422, "DATA_INVALID", "file is not UTF-8 text") from None
    reader = csv.reader(io.StringIO(text))
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration:
        raise ApiError(422, "DATA_INVALID", "the file is empty") from None
    index = {}
    missing = []
    for key, name in REQUIRED.items():
        if name not in header:
            missing.append(name)
        else:
            index[key] = header.index(name)
    if missing:
        raise ApiError(422, "DATA_INVALID", "required columns are missing", {"missing_columns": missing})
    for key, name in OPTIONAL.items():
        if name in header:
            index[key] = header.index(name)

    rows, footer, seen = [], 0, set()
    for cells in reader:
        if not cells or not any(c.strip() for c in cells):
            continue
        match = _DATE.match(cells[index["date"]].strip()) if len(cells) > index["date"] else None
        if not match:
            footer += 1
            continue
        day = dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        li_id = cells[index["li_id"]].strip()
        if (li_id, day) in seen:
            raise ApiError(422, "DATA_INVALID", "duplicate line item and date", {"line_item_id": li_id,
                                                                                   "date": day.isoformat()})
        seen.add((li_id, day))
        row = {"date": day, "li_id": li_id, "li_name": cells[index["li_name"]].strip(),
               "li_type": cells[index["li_type"]].strip()}
        for key in NUMERIC:
            row[key] = _num(cells[index[key]]) if key in index and len(cells) > index[key] else 0.0
        rows.append(row)
    if not rows:
        raise ApiError(422, "DATA_INVALID", "no data rows with a date were found")
    rows.sort(key=lambda r: (r["date"], r["li_id"]))
    return {"rows": rows, "footer_rows_skipped": footer, "columns_used": sorted(index.keys())}


