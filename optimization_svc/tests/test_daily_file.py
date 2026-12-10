"""DV360 daily file parser: footer skipping, duplicate and missing-column rejection, number handling (ingest/daily_file.py)."""
from __future__ import annotations

import csv
import datetime as dt
import io

import pytest

from optimization_svc.ingest.daily_file import parse_daily
from platform_svc.common.helpers import ApiError

HEADERS = ["Date", "Line Item ID", "Line Item", "Line Item Type", "Impressions", "Clicks", "Total Conversions",
           "Total Media Cost (Advertiser Currency)", "Revenue (Adv Currency)"]
FOOTER = [["Report Time", "2026/11/25 10:00"], ["Date Range", "2026/11/15 - 2026/11/24"], ["Group By", "Line Item"]]


def csv_bytes(rows: list[list[str]], headers: list[str] | None = None, footer: list[list[str]] | None = None) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers or HEADERS)
    writer.writerows(rows)
    writer.writerows(footer or [])
    return buffer.getvalue().encode("utf-8")


def data_row(day: str = "2026/11/15", li_id: str = "100", impressions: str = "1000", clicks: str = "10",
             conversions: str = "2", cost: str = "50.00", revenue: str = "120.00") -> list[str]:
    return [day, li_id, f"LI {li_id}", "Connected TV", impressions, clicks, conversions, cost, revenue]


def test_footer_rows_are_skipped_and_counted():
    data = csv_bytes([data_row("2026/11/15"), data_row("2026/11/16")], footer=[[]] + FOOTER)
    parsed = parse_daily(data)
    assert len(parsed["rows"]) == 2
    assert parsed["footer_rows_skipped"] == 3
    assert [r["date"] for r in parsed["rows"]] == [dt.date(2026, 11, 15), dt.date(2026, 11, 16)]


def test_rows_are_sorted_by_date_then_line_item():
    data = csv_bytes([data_row("2026-11-16", "200"), data_row("2026-11-15", "300"), data_row("2026-11-15", "100")])
    rows = parse_daily(data)["rows"]
    assert [(r["date"].isoformat(), r["li_id"]) for r in rows] == [
        ("2026-11-15", "100"), ("2026-11-15", "300"), ("2026-11-16", "200")]


def test_duplicate_line_item_and_date_is_rejected():
    data = csv_bytes([data_row("2026/11/15", "100"), data_row("2026/11/15", "100", cost="9.00")])
    with pytest.raises(ApiError) as caught:
        parse_daily(data)
    assert caught.value.status == 422
    assert caught.value.code == "DATA_INVALID"
    assert caught.value.details == {"line_item_id": "100", "date": "2026-11-15"}


def test_same_line_item_on_two_dates_is_not_a_duplicate():
    parsed = parse_daily(csv_bytes([data_row("2026/11/15", "100"), data_row("2026/11/16", "100")]))
    assert len(parsed["rows"]) == 2


def test_missing_required_column_is_rejected():
    headers = [h for h in HEADERS if h != "Total Conversions"]
    data = csv_bytes([[c for c, h in zip(data_row(), HEADERS) if h != "Total Conversions"]], headers=headers)
    with pytest.raises(ApiError) as caught:
        parse_daily(data)
    assert caught.value.code == "DATA_INVALID"
    assert caught.value.details == {"missing_columns": ["Total Conversions"]}


def test_columns_are_matched_by_name_not_by_position():
    order = list(reversed(range(len(HEADERS))))
    headers = [HEADERS[i] for i in order]
    row = [data_row()[i] for i in order]
    parsed = parse_daily(csv_bytes([row], headers=headers))
    assert parsed["rows"][0]["cost"] == 50.0
    assert parsed["rows"][0]["li_id"] == "100"


def test_thousands_separator_percent_dash_and_blank_cells():
    data = csv_bytes([data_row(impressions="1,000", clicks="12.5%", conversions="-", cost="")])
    row = parse_daily(data)["rows"][0]
    assert row["impressions"] == 1000.0
    assert row["clicks"] == 12.5
    assert row["conversions"] == 0.0
    assert row["cost"] == 0.0


def test_decimal_amounts_keep_their_precision():
    row = parse_daily(csv_bytes([data_row(cost="1,234.50", revenue=" 99.99 ")]))["rows"][0]
    assert row["cost"] == 1234.5
    assert row["revenue"] == 99.99


def test_dates_with_hyphens_and_slashes_are_both_read():
    rows = parse_daily(csv_bytes([data_row("2026-11-15", "100"), data_row("2026/11/16", "100")]))["rows"]
    assert [r["date"] for r in rows] == [dt.date(2026, 11, 15), dt.date(2026, 11, 16)]


def test_non_numeric_cell_is_rejected():
    with pytest.raises(ApiError) as caught:
        parse_daily(csv_bytes([data_row(cost="abc")]))
    assert caught.value.code == "DATA_INVALID"


def test_file_with_no_dated_rows_is_rejected():
    with pytest.raises(ApiError) as caught:
        parse_daily(csv_bytes([], footer=FOOTER))
    assert caught.value.code == "DATA_INVALID"


def test_non_utf8_file_is_rejected():
    with pytest.raises(ApiError) as caught:
        parse_daily(b"\xff\xfe\x00\x01")
    assert caught.value.code == "DATA_INVALID"
