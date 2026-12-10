"""Use-case registry loaded from config (12 section 6). ${DEMO_DATA_ROOT} is expanded from the environment."""
from __future__ import annotations

import json
from pathlib import Path

from platform_svc.common.helpers import ApiError
from platform_svc.common.settings import PROJECT_ROOT, Settings


def _expand(value: str | None, settings: Settings) -> str | None:
    if value is None:
        return None
    return value.replace("${DEMO_DATA_ROOT}", settings.demo_data_root)


def load_use_cases(settings: Settings) -> list[dict]:
    data = json.loads((PROJECT_ROOT / settings.use_cases_file).read_text(encoding="utf-8"))
    cases = []
    for case in data["use_cases"]:
        item = dict(case)
        item["reference_brief"] = _expand(case.get("reference_brief"), settings)
        cases.append(item)
    return cases


def for_environment(settings: Settings, environment_id: str, service: str | None = None) -> list[dict]:
    return [c for c in load_use_cases(settings)
            if environment_id in c.get("enabled_environments", [])
            and (service is None or c["service"] == service)]


def get_use_case(settings: Settings, environment_id: str, use_case_id: str, service: str) -> dict:
    for case in for_environment(settings, environment_id, service):
        if case["use_case_id"] == use_case_id:
            return case
    raise ApiError(404, "NOT_FOUND", "use case is not enabled for this environment", {"use_case_id": use_case_id})


def reference_path(case: dict) -> Path | None:
    ref = case.get("reference_brief")
    if not ref:
        return None
    path = Path(ref)
    return path if path.is_absolute() else PROJECT_ROOT / path
