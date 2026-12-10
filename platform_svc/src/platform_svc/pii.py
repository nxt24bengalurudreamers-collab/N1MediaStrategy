"""PII scan on upload (12 section 9; decision D-035).

Blocks a file that holds direct identifiers. Checks:
- column headers that name a person-level identifier and hold a value (email, phone, name, passport, ...);
- email addresses in any cell;
- phone numbers written with a leading + or separators (plain digit runs are IDs and are not flagged);
- card-like numbers (13 to 19 digits that pass the Luhn check) in columns whose header does not contain 'id'.
"""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+\d{1,3}[\s-]?)?\(?\d{2,4}\)?[\s-]\d{3,4}[\s-]\d{3,4}")
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_IDENTIFIER_HEADERS = (
    "email", "e-mail", "phone", "mobile", "ssn", "social security", "passport", "date of birth",
    "dob", "first name", "last name", "full name", "home address", "postcode",
)


def _luhn(number: str) -> bool:
    digits = [int(d) for d in number if d.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def scan_table(headers: list[str], rows: list[list[object]]) -> list[dict]:
    findings: dict[tuple[str, str], int] = {}

    def add(column: str, kind: str) -> None:
        findings[(column, kind)] = findings.get((column, kind), 0) + 1

    for index, header in enumerate(headers):
        name = str(header or "").strip()
        lowered = name.lower()
        for marker in _IDENTIFIER_HEADERS:
            if marker in lowered:
                if any(row[index] not in (None, "") for row in rows if index < len(row)):
                    add(name, f"identifier_column:{marker}")
                break

    for row in rows:
        for index, value in enumerate(row):
            if value in (None, ""):
                continue
            column = str(headers[index]) if index < len(headers) else f"col{index + 1}"
            text = str(value)
            if _EMAIL.search(text):
                add(column, "email")
            if _PHONE.search(text) and ("+" in text or "(" in text or text.count(" ") + text.count("-") >= 2):
                add(column, "phone")
            if "id" not in column.lower():
                for match in _CARD.finditer(text):
                    if _luhn(match.group(0)):
                        add(column, "card_number")
                        break

    return [{"column": column, "kind": kind, "count": count} for (column, kind), count in sorted(findings.items())]
