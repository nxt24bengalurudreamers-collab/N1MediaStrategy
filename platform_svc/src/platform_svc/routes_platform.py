"""Platform routes: auth, environments, use cases, uploads (with PII gate), feedback, admin (12 section 11)."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

import openpyxl
from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field

from . import auth
from .audit import audit_event
from .auth import Principal, current_principal, require_admin
from .common import ApiError, new_id, now_iso, safe_filename
from .db import execute, fetch_all, fetch_one, get_engine
from .pii import scan_table
from .settings import get_settings
from .store import ObjectStore
from .usecases import for_environment

router = APIRouter(prefix="/api/platform/v1")


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=500)


class EnvironmentIn(BaseModel):
    environment_id: str = Field(min_length=2, max_length=60)


class FeedbackIn(BaseModel):
    run_id: str
    rating: int = Field(ge=1, le=5)
    reason_code: str | None = Field(default=None, max_length=60)
    comment: str | None = Field(default=None, max_length=1000)


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=120, pattern=r"^[a-z0-9._-]+$")
    role: str = Field(pattern="^(admin|end_user)$")
    environment_id: str | None = None
    password: str = Field(min_length=12, max_length=500)


def _user_json(principal: Principal) -> dict:
    return {"user_id": principal.user_id, "username": principal.username, "role": principal.role,
            "active_environment_id": principal.active_environment_id,
            "home_environment_id": principal.home_environment_id}


@router.post("/auth/login")
def login(body: LoginIn, request: Request):
    settings = get_settings()
    engine = get_engine(settings)
    token, user = auth.login(engine, settings, body.username.strip(), body.password, request.state.request_id)
    principal = auth.principal_from_token(engine, token)
    return {"token": token, "user": {**_user_json(principal),
                                     "environments": auth.allowed_environments(engine, principal)}}


@router.post("/auth/logout", status_code=204)
def logout(request: Request, principal: Principal = Depends(current_principal)):
    auth.logout(get_engine(get_settings()), principal, request.state.request_id)
    return Response(status_code=204)


@router.get("/me")
def me(principal: Principal = Depends(current_principal)):
    engine = get_engine(get_settings())
    return {**_user_json(principal), "environments": auth.allowed_environments(engine, principal)}


@router.get("/environments")
def environments(principal: Principal = Depends(current_principal)):
    return {"items": auth.allowed_environments(get_engine(get_settings()), principal)}


@router.post("/session/environment")
def switch_environment(body: EnvironmentIn, request: Request, principal: Principal = Depends(require_admin)):
    engine = get_engine(get_settings())
    allowed = {e["environment_id"] for e in auth.allowed_environments(engine, principal)}
    if body.environment_id not in allowed:
        raise ApiError(403, "FORBIDDEN", "this admin cannot switch to that environment")
    auth.switch_environment(engine, principal, body.environment_id, request.state.request_id)
    return {"active_environment_id": body.environment_id}


@router.get("/use-cases")
def use_cases(principal: Principal = Depends(current_principal)):
    settings = get_settings()
    items = []
    for case in for_environment(settings, principal.active_environment_id):
        item = {"use_case_id": case["use_case_id"], "service": case["service"], "label": case["label"],
                "dataset_id": case["dataset_id"], "accepts": case["accepts"]}
        if case["service"] == "optimization":
            item["defaults"] = {"window_days": settings.default_window_days,
                                "horizon_days": settings.default_horizon_days}
        items.append(item)
    return {"items": items}


def _tabular_for_scan(filename: str, data: bytes) -> tuple[list[str], list[list]]:
    """Headers and rows of every sheet (xlsx) or of the file (csv), for the PII scan. Footers are included."""
    if filename.lower().endswith(".xlsx"):
        workbook = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        headers: list[str] = []
        rows: list[list] = []
        for sheet in workbook.worksheets:
            sheet_rows = [list(r) for r in sheet.iter_rows(values_only=True)]
            if not sheet_rows:
                continue
            sheet_headers = [str(h or "") for h in sheet_rows[0]]
            headers += [f"{sheet.title}!{h}" for h in sheet_headers]
            rows += [r for r in sheet_rows[1:]]
        return headers, rows
    text = data.decode("utf-8-sig", errors="replace")
    reader = list(csv.reader(io.StringIO(text)))
    if not reader:
        return [], []
    return reader[0], reader[1:]


@router.post("/uploads", status_code=201)
async def upload(request: Request, file: UploadFile = File(...), use_case_id: str = Form(...),
                 principal: Principal = Depends(current_principal)):
    settings = get_settings()
    engine = get_engine(settings)
    env = principal.active_environment_id
    cases = {c["use_case_id"]: c for c in for_environment(settings, env)}
    case = cases.get(use_case_id)
    if not case:
        raise ApiError(404, "NOT_FOUND", "use case is not enabled for this environment")
    filename = safe_filename(file.filename or "upload")
    if "_answer_key" in (file.filename or "").replace("\\", "/"):
        raise ApiError(422, "ANSWER_KEY_FILE_REJECTED", "files under _answer_key are test oracles and are not accepted")
    if Path(filename).suffix.lower() not in [a.lower() for a in case["accepts"]]:
        raise ApiError(422, "FILE_TYPE_NOT_ALLOWED", f"this use case accepts {', '.join(case['accepts'])}")
    data = await file.read()
    if len(data) == 0:
        raise ApiError(422, "VALIDATION_FAILED", "the file is empty")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ApiError(422, "VALIDATION_FAILED", f"the file is larger than {settings.max_upload_mb} MB")
    sha = hashlib.sha256(data).hexdigest()
    upload_id = new_id("upl")
    findings: list[dict] = []
    if settings.pii_scan_on_upload:
        try:
            headers, rows = _tabular_for_scan(filename, data)
        except Exception:
            raise ApiError(422, "FILE_TYPE_NOT_ALLOWED", "the file could not be read as a table") from None
        findings = scan_table(headers, rows)
    blocked = bool(findings)
    storage_uri = ""
    if not blocked:
        store = ObjectStore(settings)
        storage_uri = store.put(env, case["service"], "input", f"{upload_id}/{filename}", data)
    execute(engine,
            "INSERT INTO uploads (upload_id, environment_id, use_case_id, service, filename, size_bytes, sha256, "
            "storage_uri, pii_status, pii_findings, uploaded_by, created_at) VALUES (:id, :e, :uc, :s, :f, :n, :h, "
            ":uri, :ps, :pf, :by, :t)",
            {"id": upload_id, "e": env, "uc": use_case_id, "s": case["service"], "f": filename, "n": len(data),
             "h": sha, "uri": storage_uri, "ps": "blocked" if blocked else "clean",
             "pf": json.dumps(findings), "by": principal.user_id, "t": now_iso()})
    audit_event(engine, env, principal.user_id, "pii_blocked" if blocked else "upload_stored", "upload", upload_id,
                request.state.request_id, {"use_case_id": use_case_id, "sha256": sha, "size_bytes": len(data),
                                           "pii_findings": findings})
    if blocked:
        raise ApiError(422, "PII_BLOCKED", "the file holds direct identifiers and was not stored",
                       {"upload_id": upload_id, "columns": sorted({f["column"] for f in findings}),
                        "findings": findings})
    return {"upload_id": upload_id, "use_case_id": use_case_id, "service": case["service"], "filename": filename,
            "size_bytes": len(data), "sha256": sha, "pii_status": "clean", "storage_uri": storage_uri}


@router.post("/feedback", status_code=201)
def feedback(body: FeedbackIn, request: Request, principal: Principal = Depends(current_principal)):
    engine = get_engine(get_settings())
    run = fetch_one(engine, "SELECT run_id FROM runs WHERE run_id = :r AND environment_id = :e",
                    {"r": body.run_id, "e": principal.active_environment_id})
    if not run:
        raise ApiError(404, "NOT_FOUND", "run not found in this environment")
    feedback_id = new_id("fbk")
    execute(engine, "INSERT INTO feedback_ratings (feedback_id, run_id, environment_id, rating, reason_code, comment, "
                    "created_by, created_at) VALUES (:id, :r, :e, :rt, :rc, :c, :by, :t)",
            {"id": feedback_id, "r": body.run_id, "e": principal.active_environment_id, "rt": body.rating,
             "rc": body.reason_code, "c": body.comment, "by": principal.user_id, "t": now_iso()})
    audit_event(engine, principal.active_environment_id, principal.user_id, "feedback_recorded", "run", body.run_id,
                request.state.request_id, {"rating": body.rating})
    return {"feedback_id": feedback_id}


# ---- admin -----------------------------------------------------------------------------------------
@router.get("/admin/analytics")
def admin_analytics(principal: Principal = Depends(require_admin)):
    engine = get_engine(get_settings())
    env = principal.active_environment_id
    by_status = fetch_all(engine, "SELECT status, COUNT(*) AS n FROM runs WHERE environment_id = :e GROUP BY status",
                          {"e": env})
    by_case = fetch_all(engine, "SELECT service, COUNT(*) AS n FROM runs WHERE environment_id = :e GROUP BY service",
                        {"e": env})
    approvals = fetch_one(engine, "SELECT COUNT(*) AS n FROM approvals WHERE environment_id = :e", {"e": env})
    llm = fetch_one(engine, "SELECT COUNT(*) AS calls, SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS errors, "
                            "SUM(CASE WHEN fallback THEN 1 ELSE 0 END) AS fallbacks, AVG(latency_ms) AS avg_latency "
                            "FROM llm_calls WHERE environment_id = :e", {"e": env})
    feedback_row = fetch_one(engine, "SELECT COUNT(*) AS n, AVG(rating) AS avg_rating FROM feedback_ratings "
                                     "WHERE environment_id = :e", {"e": env})
    return {
        "environment_id": env,
        "runs": {"total": sum(r["n"] for r in by_status),
                 "by_status": {r["status"]: r["n"] for r in by_status},
                 "by_use_case": {r["service"]: r["n"] for r in by_case}},
        "approvals": {"total": approvals["n"] if approvals else 0},
        "llm": {"calls": llm["calls"] or 0, "errors": int(llm["errors"] or 0),
                "fallbacks": int(llm["fallbacks"] or 0),
                "avg_latency_ms": round(float(llm["avg_latency"] or 0), 1)},
        "feedback": {"count": feedback_row["n"] or 0,
                     "avg_rating": round(float(feedback_row["avg_rating"]), 2) if feedback_row["avg_rating"] else None},
    }


@router.get("/admin/ai-ops")
def admin_ai_ops(limit: int = 200, principal: Principal = Depends(require_admin)):
    engine = get_engine(get_settings())
    env = principal.active_environment_id
    rows = fetch_all(engine, "SELECT llm_call_id, run_id, purpose, provider_name, model, prompt_version, status, "
                             "error_code, latency_ms, input_chars, output_chars, fallback, created_at FROM llm_calls "
                             "WHERE environment_id = :e ORDER BY created_at DESC LIMIT :n",
                     {"e": env, "n": min(max(limit, 1), 500)})
    codes = fetch_all(engine, "SELECT error_code, COUNT(*) AS n FROM llm_calls WHERE environment_id = :e AND "
                              "error_code IS NOT NULL GROUP BY error_code", {"e": env})
    for row in rows:
        row["fallback"] = bool(row["fallback"])
    return {"items": rows, "error_codes": {c["error_code"]: c["n"] for c in codes}}


@router.get("/admin/governance")
def admin_governance(limit: int = 200, principal: Principal = Depends(require_admin)):
    engine = get_engine(get_settings())
    env = principal.active_environment_id
    n = min(max(limit, 1), 500)
    events = fetch_all(engine, "SELECT event_id, actor_user_id, action, entity_type, entity_id, request_id, detail_json, "
                               "created_at FROM audit_events WHERE environment_id = :e ORDER BY created_at DESC LIMIT :n",
                       {"e": env, "n": n})
    for event in events:
        event["detail"] = json.loads(event.pop("detail_json") or "{}")
    uploads = fetch_all(engine, "SELECT upload_id, use_case_id, filename, size_bytes, sha256, pii_status, pii_findings, "
                                "uploaded_by, created_at FROM uploads WHERE environment_id = :e ORDER BY created_at DESC "
                                "LIMIT :n", {"e": env, "n": n})
    for upload_row in uploads:
        upload_row["pii_findings"] = json.loads(upload_row["pii_findings"] or "[]")
    approvals = fetch_all(engine, "SELECT approval_id, run_id, plan_version, approved_by, plan_sha256, approved_at "
                                  "FROM approvals WHERE environment_id = :e ORDER BY approved_at DESC LIMIT :n",
                          {"e": env, "n": n})
    return {"audit_events": events, "uploads": uploads, "approvals": approvals}


@router.get("/admin/users")
def admin_users(principal: Principal = Depends(require_admin)):
    engine = get_engine(get_settings())
    if principal.home_environment_id is None:
        rows = fetch_all(engine, "SELECT user_id, username, role, environment_id, is_active FROM users ORDER BY username")
    else:
        rows = fetch_all(engine, "SELECT user_id, username, role, environment_id, is_active FROM users "
                                 "WHERE environment_id = :e ORDER BY username", {"e": principal.home_environment_id})
    for row in rows:
        row["is_active"] = bool(row["is_active"])
    return {"items": rows}


@router.post("/admin/users", status_code=201)
def admin_create_user(body: UserIn, request: Request, principal: Principal = Depends(require_admin)):
    settings = get_settings()
    engine = get_engine(settings)
    environment_id = body.environment_id
    if principal.home_environment_id is not None:
        # A client admin manages end users of their own environment only.
        if body.role != "end_user" or environment_id not in (None, principal.home_environment_id):
            raise ApiError(403, "FORBIDDEN", "a client admin can add end users to their own environment only")
        environment_id = principal.home_environment_id
    user_id = auth.create_user(engine, settings, principal, body.username, body.role, environment_id,
                               body.password, request.state.request_id)
    return {"user_id": user_id}


__all__ = ["router"]
