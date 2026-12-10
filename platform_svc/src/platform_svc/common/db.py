"""Database access: SQLAlchemy Core with plain SQL (dialect-neutral migrations, doc/architecture/12 section 3.2).

Migrations are read from every service folder in SERVICE_FOLDERS order, so the platform tables exist before the
strategy and optimization tables that reference them. Platform versions keep their plain names (for example 0001_v1),
service versions are prefixed (for example strategy_svc/0001_strategy_v1).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from platform_svc.common.settings import PROJECT_ROOT, Settings

SERVICE_FOLDERS = ("platform_svc", "strategy_svc", "optimization_svc")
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
            # Four processes share one SQLite file on localhost: wait for locks instead of failing at once.
            kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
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


def migration_files(folders: tuple[str, ...] = SERVICE_FOLDERS):
    for folder in folders:
        for file in sorted((PROJECT_ROOT / folder / "migrations").glob("*.sql")):
            version = file.stem if folder == "platform_svc" else f"{folder}/{file.stem}"
            yield version, file


def migrate(engine: Engine, folders: tuple[str, ...] = SERVICE_FOLDERS) -> list[str]:
    """Apply every pending migration once. Returns the versions applied now."""
    from platform_svc.common.helpers import now_iso
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"))
    applied_now: list[str] = []
    for version, file in migration_files(folders):
        with engine.begin() as conn:
            done = conn.execute(text("SELECT version FROM schema_migrations WHERE version = :v"),
                                {"v": version}).first()
            if done:
                continue
            for statement in split_sql(file.read_text(encoding="utf-8")):
                conn.exec_driver_sql(statement)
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


def execute(engine: Engine, sql: str, params: dict | None = None) -> int:
    with engine.begin() as conn:
        return conn.execute(text(sql), params or {}).rowcount
