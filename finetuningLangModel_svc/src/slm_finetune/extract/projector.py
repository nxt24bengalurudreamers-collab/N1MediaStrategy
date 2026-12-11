"""S2 — project a memory row to the allow-listed record (doc/architecture/18_domain_slm_finetuning_v1.md section 3).

Fields starting with "_" are internal (lineage id, company for the group gate). They are never written to the dataset.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import date, datetime

import pandas as pd


def source_ref(row: dict, rules: dict, salt: str) -> str:
    """HMAC of the campaign id when a salt is set; otherwise the source row number (lineage disabled)."""
    if not salt:
        return f"row_{row['_row_no']}"
    raw = str(row[rules["source_id_column"]]).encode("utf-8")
    return hmac.new(salt.encode("utf-8"), raw, hashlib.sha256).hexdigest()


def _as_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return pd.to_datetime(str(value)).date()


def campaign_period(start) -> str:
    d = _as_date(start)
    return "unknown" if d is None else f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def duration_bucket(days, buckets: list[dict]) -> str:
    if days is None:
        return "unknown"
    for b in buckets:
        if b["max_days"] is None or int(days) <= b["max_days"]:
            return b["label"]
    return "unknown"


def project(row: dict, rules: dict, salt: str) -> dict:
    record = {
        "domain": str(row["domain"]).strip(),
        "subdomain": str(row["subdomain"]).strip(),
        "campaign_period": campaign_period(row.get("start_date")),
        "duration_bucket": duration_bucket(row.get("duration_days"), rules["duration_buckets"]),
        "learnings": str(row.get("learnings") or "").strip(),
        "_source_ref": source_ref(row, rules, salt),
        "_company": str(row[rules["group_company_column"]]).strip().lower(),
    }
    extra = set(k for k in record if not k.startswith("_")) - set(rules["allowed_fields"])
    assert not extra, f"projector produced fields outside the allow-list: {extra}"
    return record


def public_view(record: dict) -> dict:
    """Only allow-listed fields: what may leave this process."""
    return {k: v for k, v in record.items() if not k.startswith("_")}
