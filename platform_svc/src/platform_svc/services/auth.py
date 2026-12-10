"""Stub authentication for V1 (12 section 8): users table, PBKDF2-SHA256, opaque session tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from sqlalchemy.engine import Engine

from platform_svc.services.audit import audit_event
from platform_svc.common.helpers import ApiError, log_event, new_id, now_iso
from platform_svc.common.db import execute, fetch_all, fetch_one, get_engine
from platform_svc.common.settings import PROJECT_ROOT, Settings, get_settings


def hash_password(password: str, iterations: int) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_b64, digest_b64 = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 base64.b64decode(salt_b64), int(iters))
    return hmac.compare_digest(base64.b64encode(digest).decode(), digest_b64)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    role: str
    home_environment_id: str | None
    active_environment_id: str
    token_hash: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


_failures: dict[str, list[float]] = {}
_failures_lock = threading.Lock()


def _check_rate_limit(username: str, limit: int) -> None:
    now = time.time()
    with _failures_lock:
        recent = [t for t in _failures.get(username, []) if now - t < 600]
        _failures[username] = recent
        if len(recent) >= limit:
            raise ApiError(429, "RATE_LIMITED", "too many failed logins; wait 10 minutes")


def _record_failure(username: str) -> None:
    with _failures_lock:
        _failures.setdefault(username, []).append(time.time())


def list_environments(engine: Engine) -> list[dict]:
    return fetch_all(engine, "SELECT environment_id, display_name, client_name, status FROM environments "
                             "WHERE status = 'active' ORDER BY environment_id")


def seed(engine: Engine, settings: Settings) -> dict:
    """Load environments and seed users. Idempotent. Passwords come from environment variables only."""
    envs = json.loads((PROJECT_ROOT / settings.environments_file).read_text(encoding="utf-8"))
    for env in envs:
        exists = fetch_one(engine, "SELECT environment_id FROM environments WHERE environment_id = :e",
                           {"e": env["environment_id"]})
        if not exists:
            execute(engine, "INSERT INTO environments (environment_id, display_name, client_name, status, created_at) "
                            "VALUES (:e, :d, :c, :s, :t)",
                    {"e": env["environment_id"], "d": env["display_name"], "c": env["client_name"],
                     "s": env.get("status", "active"), "t": now_iso()})
    seeded, skipped = [], []
    users = json.loads((PROJECT_ROOT / settings.seed_users_file).read_text(encoding="utf-8"))["users"]
    for user in users:
        if fetch_one(engine, "SELECT user_id FROM users WHERE username = :u", {"u": user["username"]}):
            continue
        password = os.environ.get(user["password_env"])
        if not password:
            skipped.append(user["username"])
            continue
        execute(engine, "INSERT INTO users (user_id, username, password_hash, role, environment_id, is_active, created_at) "
                        "VALUES (:id, :u, :h, :r, :e, :a, :t)",
                {"id": new_id("usr"), "u": user["username"],
                 "h": hash_password(password, settings.auth_pbkdf2_iterations),
                 "r": user["role"], "e": user["environment_id"], "a": True, "t": now_iso()})
        seeded.append(user["username"])
    return {"seeded_users": seeded, "skipped_no_password": skipped}


def login(engine: Engine, settings: Settings, username: str, password: str, request_id: str) -> tuple[str, dict]:
    _check_rate_limit(username, settings.login_max_failures)
    user = fetch_one(engine, "SELECT * FROM users WHERE username = :u", {"u": username})
    if not user or not user["is_active"] or not verify_password(password, user["password_hash"]):
        _record_failure(username)
        audit_event(engine, None, None, "login_failed", "user", username, request_id, {})
        raise ApiError(401, "UNAUTHENTICATED", "invalid username or password")
    active_env = user["environment_id"] or _first_active_env(engine)
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours)).isoformat(timespec="seconds")
    execute(engine, "INSERT INTO sessions (token_hash, user_id, active_environment_id, expires_at, created_at) "
                    "VALUES (:h, :u, :e, :x, :t)",
            {"h": _token_hash(token), "u": user["user_id"], "e": active_env, "x": expires, "t": now_iso()})
    audit_event(engine, active_env, user["user_id"], "login", "user", user["user_id"], request_id, {})
    log_event("login", user_id=user["user_id"], environment_id=active_env)
    return token, user


def _first_active_env(engine: Engine) -> str:
    row = fetch_one(engine, "SELECT environment_id FROM environments WHERE status = 'active' ORDER BY environment_id")
    if not row:
        raise ApiError(500, "INTERNAL_ERROR", "no active environment is configured")
    return row["environment_id"]


def principal_from_token(engine: Engine, token: str) -> Principal:
    row = fetch_one(engine,
                    "SELECT s.token_hash, s.active_environment_id, s.expires_at, u.user_id, u.username, u.role, "
                    "u.environment_id AS home_env, u.is_active FROM sessions s JOIN users u ON u.user_id = s.user_id "
                    "WHERE s.token_hash = :h", {"h": _token_hash(token)})
    if not row or not row["is_active"]:
        raise ApiError(401, "UNAUTHENTICATED", "sign in required")
    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        raise ApiError(401, "UNAUTHENTICATED", "session expired; sign in again")
    return Principal(user_id=row["user_id"], username=row["username"], role=row["role"],
                     home_environment_id=row["home_env"], active_environment_id=row["active_environment_id"],
                     token_hash=row["token_hash"])


def logout(engine: Engine, principal: Principal, request_id: str) -> None:
    execute(engine, "DELETE FROM sessions WHERE token_hash = :h", {"h": principal.token_hash})
    audit_event(engine, principal.active_environment_id, principal.user_id, "logout", "user",
                principal.user_id, request_id, {})


def switch_environment(engine: Engine, principal: Principal, environment_id: str, request_id: str) -> None:
    if not principal.is_admin:
        raise ApiError(403, "FORBIDDEN", "only admins can switch environments")
    env = fetch_one(engine, "SELECT environment_id FROM environments WHERE environment_id = :e AND status = 'active'",
                    {"e": environment_id})
    if not env:
        raise ApiError(404, "NOT_FOUND", "environment not found")
    execute(engine, "UPDATE sessions SET active_environment_id = :e WHERE token_hash = :h",
            {"e": environment_id, "h": principal.token_hash})
    audit_event(engine, environment_id, principal.user_id, "environment_switched", "environment",
                environment_id, request_id, {"from": principal.active_environment_id})


def allowed_environments(engine: Engine, principal: Principal) -> list[dict]:
    if principal.is_admin and principal.home_environment_id is None:
        return list_environments(engine)
    return [e for e in list_environments(engine) if e["environment_id"] == principal.home_environment_id]


def current_principal(request: Request) -> Principal:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ApiError(401, "UNAUTHENTICATED", "sign in required")
    engine = get_engine(get_settings())
    return principal_from_token(engine, header[7:].strip())


def require_admin(principal: Principal = Depends(current_principal)) -> Principal:
    if not principal.is_admin:
        raise ApiError(403, "FORBIDDEN", "admin role required")
    return principal


def create_user(engine: Engine, settings: Settings, actor: Principal, username: str, role: str,
                environment_id: str | None, password: str, request_id: str) -> str:
    if role not in ("admin", "end_user"):
        raise ApiError(422, "VALIDATION_FAILED", "role must be admin or end_user")
    if role == "end_user" and not environment_id:
        raise ApiError(422, "VALIDATION_FAILED", "end users need an environment_id")
    if len(password) < 12:
        raise ApiError(422, "VALIDATION_FAILED", "password must be at least 12 characters")
    if fetch_one(engine, "SELECT user_id FROM users WHERE username = :u", {"u": username}):
        raise ApiError(409, "STATE_CONFLICT", "username already exists")
    user_id = new_id("usr")
    execute(engine, "INSERT INTO users (user_id, username, password_hash, role, environment_id, is_active, created_at) "
                    "VALUES (:id, :u, :h, :r, :e, :a, :t)",
            {"id": user_id, "u": username, "h": hash_password(password, settings.auth_pbkdf2_iterations),
             "r": role, "e": environment_id, "a": True, "t": now_iso()})
    audit_event(engine, actor.active_environment_id, actor.user_id, "user_created", "user", user_id, request_id,
                {"role": role, "environment_id": environment_id})
    return user_id


def list_users(engine: Engine) -> list[dict]:
    return fetch_all(engine, "SELECT user_id, username, role, environment_id, is_active FROM users ORDER BY username")


__all__ = ["Principal", "hash_password", "verify_password", "seed", "login", "principal_from_token", "logout",
           "switch_environment", "allowed_environments", "current_principal", "require_admin", "create_user",
           "list_users", "list_environments"]
