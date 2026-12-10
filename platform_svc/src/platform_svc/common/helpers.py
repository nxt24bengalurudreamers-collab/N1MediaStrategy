"""Small shared helpers: errors, ids, time, structured logging."""
from __future__ import annotations

import json
import logging
import re
import secrets
import sys
from datetime import datetime, timezone


class ApiError(Exception):
    """An error that the API turns into the standard envelope (doc/api/09 error envelope)."""

    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


def now_iso() -> str:
    # Microseconds so that rows written in the same second keep their order (chat history sorts on this).
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(name: str, max_len: int = 120) -> str:
    cleaned = _SAFE.sub("_", name).strip("._")
    return (cleaned or "file")[:max_len]


_logger = logging.getLogger("media_engine")
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)
    _logger.propagate = False


def log_event(event: str, **fields) -> None:
    """One JSON line per event. Never pass prompts, file contents or secrets here."""
    record = {"ts": now_iso(), "event": event, **fields}
    _logger.info(json.dumps(record, default=str))
