"""Client media brief (IO workbook) parser, shared by strategy and optimization.

Reads by label and by header text, never by cell address (doc/data/08_dataset_contract_dv360.md section 3).
Every value keeps the sheet and row it came from, so the observed layer can cite it.
"""
from __future__ import annotations

import datetime as dt
from io import BytesIO
import re

import openpyxl

from platform_svc.common.helpers import ApiError

REQUIRED_SHEETS = ("IO Summary", "Insertion Orders", "Line Items", "Guardrails")
_SOCIAL = ("social", "meta", "facebook", "instagram", "tiktok", "snap", "pinterest", "linkedin")
_SEARCH = ("search", "sem", "google ads", "bing", "paid search")


def channel_for_type(type_label: str) -> str:
    """Channel group for a line-item type. Programmatic is the default (DV360 types in the CH031 pack)."""
    lowered = (type_label or "").lower()
    if any(word in lowered for word in _SOCIAL):
        return "social"
    if any(word in lowered for word in _SEARCH):
        return "search"
    return "programmatic"


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _number(value, label: str) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[,\s]", "", _text(value))
    try:
        return float(cleaned)
    except ValueError:
        raise ApiError(422, "BRIEF_INVALID", f"'{label}' is not a number", {"label": label}) from None


def _date(value, label: str) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = _text(value)
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ApiError(422, "BRIEF_INVALID", f"'{label}' is not a date", {"label": label})


def _sheet(workbook, name: str):
    for sheet in workbook.worksheets:
        if sheet.title.strip().lower() == name.lower():
            return sheet
    raise ApiError(422, "BRIEF_INVALID", f"sheet '{name}' is missing", {"missing_sheet": name})


def _header_row(rows: list[tuple[int, list]], must: tuple[str, ...], sheet: str) -> tuple[int, list[str]]:
    for row_no, cells in rows:
        labels = [_text(c) for c in cells]
        if all(any(label.lower().startswith(m.lower()) for label in labels) for m in must):
            return row_no, labels
    raise ApiError(422, "BRIEF_INVALID", f"header row not found in '{sheet}'", {"sheet": sheet, "needs": list(must)})


def _col(labels: list[str], prefix: str, sheet: str, exact: bool = False) -> int:
    for index, label in enumerate(labels):
        if (label.lower() == prefix.lower()) if exact else label.lower().startswith(prefix.lower()):
            return index
    raise ApiError(422, "BRIEF_INVALID", f"column '{prefix}' missing in '{sheet}'", {"sheet": sheet, "column": prefix})


def _currency_from_header(labels: list[str]) -> str | None:
    for label in labels:
        match = re.search(r"\(([A-Z]{3})\)", label)
        if match:
            return match.group(1)
    return None


def parse_brief(data: bytes) -> dict:
    try:
        workbook = openpyxl.load_workbook(BytesIO(data), data_only=True)
    except Exception as exc:
        raise ApiError(422, "BRIEF_INVALID", "file is not a readable Excel workbook",
                       {"reason": type(exc).__name__}) from None
    for name in REQUIRED_SHEETS:
        _sheet(workbook, name)

    # IO Summary: key-value by label, keep the source row for each value.
    summary: dict[str, tuple[object, int]] = {}
    for row_no, cells in enumerate(_sheet(workbook, "IO Summary").iter_rows(values_only=True), start=1):
        if len(cells) >= 2 and cells[0] not in (None, "") and cells[1] not in (None, ""):
            label = _text(cells[0])
            if label.lower() != "field":
                summary.setdefault(label, (cells[1], row_no))

    def pick(prefix: str, required: bool = True):
        for label, (value, row_no) in summary.items():
            if label.lower().startswith(prefix.lower()):
                return label, value, row_no
        if required:
            raise ApiError(422, "BRIEF_INVALID", f"IO Summary label '{prefix}' is missing", {"label": prefix})
        return None

    _, advertiser, adv_row = pick("Advertiser")
    _, dataset_id, ds_row = pick("Dataset ID", required=False) or (None, None, None)
    _, market, mkt_row = pick("Market")
    currency_pick = pick("Currency", required=False)
    total_label, total_value, total_row = pick("Total budget")
    currency = _text(currency_pick[1]) if currency_pick else None
    if not currency:
        match = re.search(r"\(([A-Z]{3})\)", total_label)
        currency = match.group(1) if match else None
    if not currency:
        raise ApiError(422, "BRIEF_INVALID", "currency is not stated in the brief")
    _, objective, obj_row = pick("Objective")
    _, campaign, camp_row = pick("Campaign")
    _, start_value, start_row = pick("Flight start")
    _, end_value, end_row = pick("Flight end")
    _, days_value, days_row = pick("Flight days")
    basis_pick = pick("Budget basis", required=False)
    as_of_pick = pick("As-of date", required=False)
    elapsed_pick = pick("Flight days elapsed", required=False)
    stage_pick = pick("Stage at as-of date", required=False)
    perf_pick = pick("Performance rule", required=False)
    pacing_pick = pick("Pacing rule", required=False)
    good_pick = pick("Good performance if KPI index", required=False)
    band_pick = pick("On-track pacing band", required=False)
    conv_pick = pick("Conversion counting", required=False)
    campaign_id_pick = pick("Campaign ID", required=False)
    adv_id_pick = pick("Advertiser ID", required=False)
    vertical_pick = pick("Vertical", required=False) or pick("Domain", required=False)
    subdomain_pick = pick("Subdomain", required=False) or pick("Sub-vertical", required=False)
    brand_pick = pick("Brand", required=False)

    total_budget = _number(total_value, total_label)
    facts_rows = {
        "advertiser": ("Advertiser", advertiser, adv_row),
        "market": ("Market", market, mkt_row),
        "currency": ("Currency", currency, currency_pick[2] if currency_pick else total_row),
        "total_budget": (total_label, total_budget, total_row),
        "objective": ("Objective", objective, obj_row),
        "campaign": ("Campaign", campaign, camp_row),
    }

    # Insertion Orders
    io_rows = [(n, list(c)) for n, c in enumerate(_sheet(workbook, "Insertion Orders").iter_rows(values_only=True), 1)]
    io_header_no, io_labels = _header_row(io_rows, ("IO ID", "Insertion Order"), "Insertion Orders")
    c_io, c_name = _col(io_labels, "IO ID", "Insertion Orders"), _col(io_labels, "Insertion Order", "Insertion Orders")
    c_budget = _col(io_labels, "Budget", "Insertion Orders")
    c_pacing = next((i for i, l in enumerate(io_labels) if l.lower().startswith("pacing")), None)
    io_currency = _currency_from_header(io_labels)
    ios = []
    for row_no, cells in io_rows:
        if row_no <= io_header_no or not cells or cells[c_io] in (None, ""):
            continue
        ios.append({
            "io_id": _text(cells[c_io]).replace(".0", ""),
            "name": _text(cells[c_name]),
            "budget": _number(cells[c_budget], "IO budget"),
            "pacing": (_text(cells[c_pacing]).lower() if c_pacing is not None and cells[c_pacing] else "even"),
            "source": f"Insertion Orders!row {row_no}",
        })

    # Line Items
    li_rows = [(n, list(c)) for n, c in enumerate(_sheet(workbook, "Line Items").iter_rows(values_only=True), 1)]
    li_header_no, li_labels = _header_row(li_rows, ("Line Item ID", "IO ID"), "Line Items")
    c_li_id = _col(li_labels, "Line Item ID", "Line Items")
    c_li_name = _col(li_labels, "Line Item", "Line Items", exact=True)
    c_li_io = _col(li_labels, "IO ID", "Line Items")
    c_li_type = _col(li_labels, "Type", "Line Items")
    c_li_budget = _col(li_labels, "Budget", "Line Items")
    c_kpi = _col(li_labels, "KPI", "Line Items")
    c_target = _col(li_labels, "KPI target", "Line Items")
    c_dir = _col(li_labels, "KPI direction", "Line Items")
    c_cap = next((i for i, l in enumerate(li_labels) if l.lower().startswith("frequency cap")), None)
    line_items = []
    for row_no, cells in li_rows:
        if row_no <= li_header_no or not cells or cells[c_li_id] in (None, ""):
            continue
        direction = "higher_is_better" if "higher" in _text(cells[c_dir]).lower() else "lower_is_better"
        line_items.append({
            "line_item_id": _text(cells[c_li_id]).replace(".0", ""),
            "name": _text(cells[c_li_name]),
            "io_id": _text(cells[c_li_io]).replace(".0", ""),
            "type": _text(cells[c_li_type]),
            "channel": channel_for_type(_text(cells[c_li_type])),
            "budget": _number(cells[c_li_budget], "line budget"),
            "kpi_name": _text(cells[c_kpi]),
            "kpi_target": _number(cells[c_target], "KPI target"),
            "kpi_direction": direction,
            "frequency_cap_per_week": (int(_number(cells[c_cap], "frequency cap"))
                                       if c_cap is not None and cells[c_cap] not in (None, "") else None),
            "source": f"Line Items!row {row_no}",
        })

    # Guardrails
    g_rows = [(n, list(c)) for n, c in enumerate(_sheet(workbook, "Guardrails").iter_rows(values_only=True), 1)]
    g_header_no, g_labels = _header_row(g_rows, ("Guardrail", "Threshold"), "Guardrails")
    c_g, c_t, c_a = (_col(g_labels, "Guardrail", "Guardrails"), _col(g_labels, "Threshold", "Guardrails"),
                     _col(g_labels, "Applies", "Guardrails"))
    guardrails = []
    for row_no, cells in g_rows:
        if row_no <= g_header_no or not cells or cells[c_g] in (None, ""):
            continue
        label = _text(cells[c_g])
        lowered = label.lower()
        guardrails.append({
            "metric": label,
            "operator": ">=" if "minimum" in lowered else "<=",
            "threshold": _number(cells[c_t], "guardrail threshold"),
            "applies_to": _text(cells[c_a]),
            "source": f"Guardrails!row {row_no}",
        })

    # Reconciliation (G-01): IO budgets to total; line budgets to their IO.
    io_sum = round(sum(io["budget"] for io in ios), 2)
    if abs(io_sum - total_budget) > 0.5:
        raise ApiError(422, "BUDGET_MISMATCH", "IO budgets do not add up to the total budget",
                       {"io_sum": io_sum, "total_budget": total_budget})
    for io in ios:
        li_sum = round(sum(li["budget"] for li in line_items if li["io_id"] == io["io_id"]), 2)
        if abs(li_sum - io["budget"]) > 0.5:
            raise ApiError(422, "BUDGET_MISMATCH", "line budgets do not add up to their IO budget",
                           {"io_id": io["io_id"], "line_sum": li_sum, "io_budget": io["budget"]})
    if not ios or not line_items:
        raise ApiError(422, "BRIEF_INVALID", "the brief has no insertion orders or no line items")

    flight_start = _date(start_value, "Flight start")
    flight_end = _date(end_value, "Flight end")
    flight_days = int(_number(days_value, "Flight days"))
    elapsed = int(_number(elapsed_pick[1], elapsed_pick[0])) if elapsed_pick else None
    as_of = _date(as_of_pick[1], as_of_pick[0]) if as_of_pick else None

    return {
        "dataset_id": _text(dataset_id) or None,
        "advertiser": _text(advertiser),
        "advertiser_id": _text(adv_id_pick[1]) if adv_id_pick else None,
        "vertical": _text(vertical_pick[1]) if vertical_pick else None,
        "subdomain": _text(subdomain_pick[1]) if subdomain_pick else None,
        "brand": _text(brand_pick[1]) if brand_pick else None,
        "market": _text(market),
        "currency": currency,
        "objective": _text(objective).lower(),
        "campaign_name": _text(campaign),
        "campaign_id": _text(campaign_id_pick[1]) if campaign_id_pick else None,
        "flight_start": flight_start,
        "flight_end": flight_end,
        "flight_days": flight_days,
        "flight_days_elapsed": elapsed,
        "as_of_date": as_of,
        "stage": _text(stage_pick[1]).lower() if stage_pick else None,
        "total_budget": total_budget,
        "budget_basis": _text(basis_pick[1]) if basis_pick else None,
        "pacing_rule": _text(pacing_pick[1]) if pacing_pick else None,
        "performance_rule": _text(perf_pick[1]) if perf_pick else None,
        "good_index_threshold": _number(good_pick[1], good_pick[0]) if good_pick else None,
        "pacing_band": _text(band_pick[1]) if band_pick else None,
        "conversion_counting": _text(conv_pick[1]) if conv_pick else None,
        "ios": ios,
        "line_items": line_items,
        "guardrails": guardrails,
        "sources": {
            "advertiser": f"IO Summary!row {adv_row}",
            "market": f"IO Summary!row {mkt_row}",
            "total_budget": f"IO Summary!row {total_row}",
            "flight_start": f"IO Summary!row {start_row}",
            "flight_end": f"IO Summary!row {end_row}",
            "flight_days": f"IO Summary!row {days_row}",
            "objective": f"IO Summary!row {obj_row}",
            "campaign": f"IO Summary!row {camp_row}",
        },
        "io_currency_header": io_currency,
    }
