"""Reference brief for an optimization use case: the client IO workbook that holds budgets, KPI targets and guardrails.

The path comes from the use case config (platform_svc/config/demo_use_cases.json, field reference_brief). The
workbook is parsed by platform_svc.brief.parse_brief, which reads by label and header text, never by cell address.
"""
from __future__ import annotations

from pathlib import Path

from platform_svc.services.brief import parse_brief
from platform_svc.common.helpers import ApiError
from platform_svc.services.usecases import reference_path


def reference_file(case: dict) -> Path:
    """The workbook path for this use case. Raises NOT_FOUND when it is not configured or not on the server."""
    path = reference_path(case)
    if path is None or not path.exists():
        raise ApiError(404, "NOT_FOUND", "the reference brief for this use case is not available on the server")
    return path


def load_reference_brief(case: dict) -> dict:
    """The brief as a dict: totals, currency, flight dates, line items (budget, KPI, target), guardrails, sources."""
    return parse_brief(reference_file(case).read_bytes())
