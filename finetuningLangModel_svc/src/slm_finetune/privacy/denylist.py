"""S2 — build the deny-list (doc/governance/18_slm_learning_anonymisation.md section 2, T2).

Sources: every company and brand in the WHOLE memory table (not only the row being scrubbed), every tenant
(client environment) name, and the extra terms file. Each name gives its full form plus its distinctive words.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from ..config import PipelineError

_SPLIT = re.compile(r"[\s\-_/&.,']+")


@dataclass(frozen=True)
class DenyTerm:
    text: str            # as written in the source, e.g. "Crunchline Chips"
    kind: str            # company | brand | tenant | extra
    case_sensitive: bool  # common English words (e.g. "Target") match only when capitalised


def _words(name: str) -> list[str]:
    return [w for w in _SPLIT.split(name) if w]


def _tenant_names(path: Path) -> list[str]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    names = []
    for env in data if isinstance(data, list) else data.get("environments", []):
        for key in ("client_name", "display_name", "environment_id"):
            if env.get(key):
                names.append(str(env[key]))
    return names


def _extra_terms(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]


def build_denylist(rows: list[dict], rules: dict, tenant_file: Path, extra_file: Path) -> list[DenyTerm]:
    cfg = rules["denylist"]
    generic = {t.lower() for t in cfg["generic_name_tokens"]}
    case_sensitive = {t.lower() for t in cfg.get("case_sensitive_terms", [])}
    min_len = int(cfg["min_token_length"])

    names: list[tuple[str, str]] = []
    kind_of = {"company_name": "company", "brand_name": "brand"}
    for col in rules["identity_columns"]:
        for row in rows:
            if row.get(col):
                names.append((str(row[col]).strip(), kind_of.get(col, "company")))
    names += [(n, "tenant") for n in _tenant_names(tenant_file)]
    names += [(n, "extra") for n in _extra_terms(extra_file)]

    terms: dict[str, DenyTerm] = {}

    def add(text: str, kind: str) -> None:
        key = text.lower()
        if key in terms or len(text) < 2:
            return
        terms[key] = DenyTerm(text=text, kind=kind, case_sensitive=key in case_sensitive)

    for name, kind in names:
        add(name, kind)
        words = _words(name)
        if len(words) > 1:
            for w in words:
                if len(w) >= min_len and w.lower() not in generic and not w.isdigit():
                    add(w, kind)

    if not terms:
        raise PipelineError("DENYLIST_EMPTY", "No company, brand or tenant names found; refusing to build a dataset without a deny-list")
    # Longest first, so a full name is replaced before its words.
    return sorted(terms.values(), key=lambda t: len(t.text), reverse=True)
