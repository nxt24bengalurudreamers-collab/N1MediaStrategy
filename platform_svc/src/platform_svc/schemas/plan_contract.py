"""Plan and chat contracts: schema checks and the four-layer rule (12 section 7 and 10; decision D-033)."""
from __future__ import annotations

import json
from functools import lru_cache

from jsonschema import Draft202012Validator

from platform_svc.common.settings import PLATFORM_DIR

LAYERS = ("observed", "analysed", "proposed", "justified")


@lru_cache(maxsize=None)
def _schema(name: str) -> dict:
    return json.loads((PLATFORM_DIR / "schemas" / name).read_text(encoding="utf-8"))


def plan_schema() -> dict:
    return _schema("plan_schema_v1.json")


def chat_schema() -> dict:
    return _schema("chat_response_schema_v1.json")


def schema_errors(schema: dict, document: dict) -> list[str]:
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    errors = sorted(validator.iter_errors(document), key=lambda e: [str(p) for p in e.absolute_path])
    out = []
    for error in errors[:12]:
        where = "/".join(str(p) for p in error.absolute_path) or "$"
        out.append(f"{where}: {error.message}")
    return out


def four_layers_missing(document: dict) -> list[str]:
    layers = document.get("layers") or {}
    return [name for name in LAYERS if not layers.get(name)]


def layer_payloads(document: dict) -> dict[str, dict]:
    layers = document.get("layers") or {}
    return {name: layers.get(name, {}) for name in LAYERS}
