"""Database access. SQLAlchemy Core with plain SQL (dialect-neutral V1 migrations, see 12 section 3.2)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .settings import PLATFORM_DIR, PROJECT_ROOT, Settings

_engines: dict[str, Engine] = {}


def normalise_url(url: str) -> str:
    """Make a relative SQLite path absolute against the project root and create its folder."""
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///"):]
        path = Path(raw)
        if not path.is_absolute():
            path = PROJECT_ROOT / raw
        path.parent.mkdir(parents=True, exist_ok=True)
        return "sqlite:///" + path.as_posix()
    return url


def get_engine(settings: Settings) -> Engine:
    key = settings.database_url
    if key not in _engines:
        url = normalise_url(key)
        kwargs: dict[str, Any] = {}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _engines[key] = create_engine(url, pool_pre_ping=True, **kwargs)
    return _engines[key]


def reset_engines() -> None:
    for engine in _engines.values():
        engine.dispose()
    _engines.clear()


def split_sql(script: str) -> list[str]:
    lines = [line for line in script.splitlines() if not line.strip().startswith("--")]
    body = "\n".join(lines)
    return [s.strip() for s in re.split(r";\s*(?:\n|$)", body) if s.strip()]


def migrate(engine: Engine) -> list[str]:
    """Apply every migrations/*.sql file once, in filename order. Returns the versions applied now."""
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"))
    applied_now: list[str] = []
    for file in sorted((PLATFORM_DIR / "migrations").glob("*.sql")):
        version = file.stem
        with engine.begin() as conn:
            done = conn.execute(text("SELECT version FROM schema_migrations WHERE version = :v"),
                                {"v": version}).first()
            if done:
                continue
            for statement in split_sql(file.read_text(encoding="utf-8")):
                conn.exec_driver_sql(statement)
            from .common import now_iso
            conn.execute(text("INSERT INTO schema_migrations (version, applied_at) VALUES (:v, :t)"),
                         {"v": version, "t": now_iso()})
            applied_now.append(version)
    return applied_now


def fetch_all(engine: Engine, sql: str, params: dict | None = None) -> list[dict]:
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(text(sql), params or {}).mappings().all()]


def fetch_one(engine: Engine, sql: str, params: dict | None = None) -> dict | None:
    rows = fetch_all(engine, sql, params)
    return rows[0] if rows else None


def execute(engine: Engine, sql: str, params: dict | None = None) -> None:
    with engine.begin() as conn:
        conn.execute(text(sql), params or {})
