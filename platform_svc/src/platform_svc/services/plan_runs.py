"""Generic plan run engine shared by strategy and optimization (12 sections 7.1 to 7.4).

A run has an ordered list of stages, plan versions, four-layer traces, LLM call records, optional chat, and an
approval that unlocks the Excel export. Each run executes in a background thread. Stage state is saved to the
database at every change so the UI can poll it.
"""
from __future__ import annotations

from platform_svc.services.trace import add_link
import hashlib
import json
import threading
from typing import Callable

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from platform_svc.services.audit import audit_event
from platform_svc.services.auth import Principal, current_principal
from platform_svc.common.helpers import ApiError, log_event, new_id, now_iso
from platform_svc.common.db import execute, fetch_all, fetch_one, get_engine
from platform_svc.llm import LLMFailed
from platform_svc.schemas.plan_contract import LAYERS
from platform_svc.common.settings import Settings, get_settings
from platform_svc.common.store import ObjectStore
from platform_svc.services.usecases import get_use_case, load_use_cases
from platform_svc.models.requests import ApprovalIn, ChatIn, RunCreate

ACTIVE_STATUSES = ("queued", "running")
CHAT_READY_STATUSES = ("succeeded", "needs_review")


class NeedsReview(Exception):
    """The pipeline produced an output that a human must look at. The invalid version is still saved."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def initial_stages(stage_names: list[tuple[str, str]]) -> list[dict]:
    return [{"name": n, "label": label, "status": "pending", "started_at": None, "finished_at": None,
             "detail": None} for n, label in stage_names]


class RunContext:
    def __init__(self, settings: Settings, engine: Engine, store: ObjectStore, run: dict, service: str,
                 actor_id: str, request_id: str | None):
        self.settings = settings
        self.engine = engine
        self.store = store
        self.service = service
        self.run_id: str = run["run_id"]
        self.trace_id: str = run["trace_id"]
        self.env: str = run["environment_id"]
        self.use_case_id: str = run["use_case_id"]
        self.upload_id: str = run["upload_id"]
        self.params: dict = json.loads(run.get("params_json") or "{}")
        self.stages: list[dict] = json.loads(run["stages_json"])
        self.actor_id = actor_id
        self.request_id = request_id
        self._lock = threading.Lock()

    # ---- stages and status -------------------------------------------------------------------------
    def _persist(self, stage_name: str | None = None) -> None:
        execute(self.engine, "UPDATE runs SET stages_json = :s, stage = :st, updated_at = :t WHERE run_id = :r",
                {"s": json.dumps(self.stages), "st": stage_name, "t": now_iso(), "r": self.run_id})

    def _stage(self, name: str) -> dict:
        for stage in self.stages:
            if stage["name"] == name:
                return stage
        raise KeyError(name)

    def start(self, name: str, detail: str | None = None) -> None:
        with self._lock:
            stage = self._stage(name)
            stage.update(status="running", started_at=now_iso(), detail=detail)
            self.set_status("running", stage=name)

    def done(self, name: str, detail: str | None = None) -> None:
        with self._lock:
            stage = self._stage(name)
            stage.update(status="done", finished_at=now_iso(), detail=detail or stage.get("detail"))
            self._persist(name)
        log_event("stage_done", run_id=self.run_id, environment_id=self.env, stage=name)

    def failed(self, name: str, detail: str | None = None) -> None:
        with self._lock:
            stage = self._stage(name)
            stage.update(status="failed", finished_at=now_iso(), detail=detail)
            self._persist(name)

    def set_status(self, status: str, stage: str | None = None, error_code: str | None = None,
                   error_message: str | None = None, provider: str | None = None, model: str | None = None,
                   fallback: bool | None = None, approval_status: str | None = None,
                   export_uri: str | None = None) -> None:
        fields = {"status": status, "updated": now_iso(), "run": self.run_id}
        sets = ["status = :status", "updated_at = :updated"]
        if stage is not None:
            sets.append("stage = :stage")
            fields["stage"] = stage
        if error_code is not None or status in ("succeeded", "running"):
            sets += ["error_code = :ec", "error_message = :em"]
            fields.update(ec=error_code, em=error_message)
        if provider is not None:
            sets += ["provider_name = :pn", "model = :model"]
            fields.update(pn=provider, model=model)
        if fallback is not None:
            sets.append("fallback = :fb")
            fields["fb"] = bool(fallback)
        if approval_status is not None:
            sets.append("approval_status = :ap")
            fields["ap"] = approval_status
        if export_uri is not None:
            sets.append("export_uri = :ex")
            fields["ex"] = export_uri
        execute(self.engine, f"UPDATE runs SET {', '.join(sets)}, stages_json = :s WHERE run_id = :run",
                {**{k: v for k, v in fields.items() if k not in ("updated", "run", "status", "stage")},
                 "status": status, "updated": fields["updated"], "run": self.run_id,
                 "stage": fields.get("stage"), "s": json.dumps(self.stages)})
        log_event("run_status", run_id=self.run_id, environment_id=self.env, status=status, stage=stage,
                  error_code=error_code)

    def update_params(self, extra: dict) -> None:
        self.params.update(extra)
        execute(self.engine, "UPDATE runs SET params_json = :p WHERE run_id = :r",
                {"p": json.dumps(self.params, default=str), "r": self.run_id})

    # ---- storage ----------------------------------------------------------------------------------
    def write_output(self, relative: str, data: bytes) -> str:
        return self.store.put(self.env, self.service, "output", f"{self.run_id}/{relative}", data)

    def read(self, uri: str) -> bytes:
        return self.store.get(uri)

    def current_version(self) -> int:
        row = fetch_one(self.engine, "SELECT current_version FROM runs WHERE run_id = :r", {"r": self.run_id})
        return int(row["current_version"]) if row else 0

    def save_version(self, plan: dict, valid: bool, validation: dict, change_request: str | None = None,
                     parent_version: int | None = None) -> int:
        version = self.current_version() + 1
        plan["plan_meta"]["version"] = version
        plan["plan_meta"]["run_id"] = self.run_id
        plan["plan_meta"]["parent_version"] = parent_version
        plan["plan_meta"]["change_request"] = change_request
        plan["validation"] = {**validation, "checked_by": "code"}
        data = json.dumps(plan, indent=2, default=str, ensure_ascii=False).encode("utf-8")
        sha = hashlib.sha256(data).hexdigest()
        uri = self.write_output(f"plan_v{version}.json", data)
        execute(self.engine,
                "INSERT INTO plan_versions (plan_version_id, run_id, environment_id, version, parent_version, "
                "change_request, plan_uri, plan_sha256, valid, validation_json, created_at) VALUES (:id, :r, :e, :v, "
                ":pv, :cr, :uri, :sha, :valid, :vj, :t)",
                {"id": new_id("pv"), "r": self.run_id, "e": self.env, "v": version, "pv": parent_version,
                 "cr": change_request, "uri": uri, "sha": sha, "valid": bool(valid),
                 "vj": json.dumps(validation, default=str), "t": now_iso()})
        for layer in LAYERS:
            execute(self.engine,
                    "INSERT INTO reasoning_traces (trace_row_id, run_id, environment_id, plan_version, layer, "
                    "payload_json, created_at) VALUES (:id, :r, :e, :v, :layer, :p, :t)",
                    {"id": new_id("trc"), "r": self.run_id, "e": self.env, "v": version, "layer": layer,
                     "p": json.dumps(plan["layers"][layer], default=str, ensure_ascii=False), "t": now_iso()})
        execute(self.engine, "UPDATE runs SET current_version = :v WHERE run_id = :r",
                {"v": version, "r": self.run_id})
        log_event("plan_version_saved", run_id=self.run_id, environment_id=self.env, version=version, valid=valid)
        return version

    def load_version(self, version: int) -> dict | None:
        row = fetch_one(self.engine, "SELECT plan_uri FROM plan_versions WHERE run_id = :r AND version = :v",
                        {"r": self.run_id, "v": version})
        if not row:
            return None
        return json.loads(self.read(row["plan_uri"]).decode("utf-8"))

    def version_row(self, version: int) -> dict | None:
        return fetch_one(self.engine, "SELECT * FROM plan_versions WHERE run_id = :r AND version = :v",
                         {"r": self.run_id, "v": version})

    def record_llm(self, purpose: str, prompt_version: str, system: str, user_text: str, *,
                   result=None, failure: LLMFailed | None = None, output_text: str | None = None,
                   error_code: str | None = None) -> str:
        from platform_svc.llm import prompt_sha256
        call_id = new_id("llm")
        prompt_uri = self.write_output(f"llm/{call_id}_prompt.txt", (system + "\n---\n" + user_text).encode("utf-8"))
        response_uri = None
        if output_text is not None:
            response_uri = self.write_output(f"llm/{call_id}_response.txt", output_text.encode("utf-8"))
        if result is not None:
            status, provider, model = ("fallback" if result.fallback else "ok"), result.provider, result.model
            latency, fallback, code = result.latency_ms, result.fallback, None
        elif failure is not None:
            status, provider, model = "error", failure.provider, failure.model
            latency, fallback, code = failure.latency_ms, False, failure.code
        else:
            status, provider, model, latency, fallback, code = "error", "none", "none", 0, False, error_code
        execute(self.engine,
                "INSERT INTO llm_calls (llm_call_id, run_id, environment_id, purpose, provider_name, model, "
                "prompt_version, prompt_sha256, prompt_uri, response_uri, status, error_code, latency_ms, "
                "input_chars, output_chars, fallback, created_at) VALUES (:id, :r, :e, :p, :pn, :m, :pv, :ps, :pu, "
                ":ru, :st, :ec, :lat, :ic, :oc, :fb, :t)",
                {"id": call_id, "r": self.run_id, "e": self.env, "p": purpose, "pn": provider, "m": model,
                 "pv": prompt_version, "ps": prompt_sha256(system, user_text), "pu": prompt_uri, "ru": response_uri,
                 "st": status, "ec": code, "lat": latency, "ic": len(system) + len(user_text),
                 "oc": len(output_text or ""), "fb": bool(fallback), "t": now_iso()})
        execute(self.engine, "UPDATE runs SET provider_name = :pn, model = :m, fallback = :fb WHERE run_id = :r",
                {"pn": provider, "m": model, "fb": bool(fallback), "r": self.run_id})
        log_event("llm_call", run_id=self.run_id, environment_id=self.env, purpose=purpose, provider=provider,
                  status=status, latency_ms=latency, error_code=code)
        return call_id

    def audit(self, action: str, entity_type: str, entity_id: str | None, detail: dict | None = None) -> None:
        audit_event(self.engine, self.env, self.actor_id, action, entity_type, entity_id, self.request_id, detail)


PipelineFn = Callable[[RunContext, dict], None]


def launch(ctx: RunContext, case: dict, pipeline: PipelineFn) -> None:
    def target() -> None:
        try:
            pipeline(ctx, case)
        except NeedsReview as exc:
            ctx.set_status("needs_review", error_code=exc.code, error_message=exc.message)
            ctx.audit("run_needs_review", "run", ctx.run_id, {"code": exc.code})
        except LLMFailed as exc:
            current = next((s["name"] for s in ctx.stages if s["status"] == "running"), "calling_llm")
            ctx.failed(current, exc.message)
            ctx.set_status("failed", error_code=exc.code, error_message=exc.message, provider=exc.provider,
                           model=exc.model)
            ctx.audit("run_failed", "run", ctx.run_id, {"code": exc.code})
        except ApiError as exc:
            current = next((s["name"] for s in ctx.stages if s["status"] == "running"), None)
            if current:
                ctx.failed(current, exc.message)
            ctx.set_status("failed", error_code=exc.code, error_message=exc.message)
            ctx.audit("run_failed", "run", ctx.run_id, {"code": exc.code})
        except Exception as exc:  # last resort: no stack trace in the API, the type goes to the log
            log_event("run_exception", run_id=ctx.run_id, error_type=type(exc).__name__)
            current = next((s["name"] for s in ctx.stages if s["status"] == "running"), None)
            if current:
                ctx.failed(current, "internal error")
            ctx.set_status("failed", error_code="INTERNAL_ERROR", error_message="internal error; see server log")
            ctx.audit("run_failed", "run", ctx.run_id, {"code": "INTERNAL_ERROR"})

    threading.Thread(target=target, name=f"run-{ctx.run_id}", daemon=True).start()


# ---- views -----------------------------------------------------------------------------------------
def run_view(run: dict) -> dict:
    stages = json.loads(run["stages_json"])
    error = None
    if run.get("error_code"):
        error = {"code": run["error_code"], "message": run.get("error_message")}
    return {
        "run_id": run["run_id"],
        "trace_id": run["trace_id"],
        "use_case_id": run["use_case_id"],
        "service": run["service"],
        "status": run["status"],
        "stage": run.get("stage"),
        "stages": [{k: s.get(k) for k in ("name", "label", "status", "started_at", "finished_at", "detail")}
                   for s in stages],
        "current_version": run["current_version"],
        "approval_status": run["approval_status"],
        "error": error,
        "provider": {"name": run.get("provider_name"), "model": run.get("model"),
                     "fallback": bool(run.get("fallback"))},
        "params": json.loads(run.get("params_json") or "{}"),
        "created_at": run["created_at"],
        "updated_at": run["updated_at"],
    }


def _run_for(engine: Engine, run_id: str, environment_id: str) -> dict:
    run = fetch_one(engine, "SELECT * FROM runs WHERE run_id = :r AND environment_id = :e",
                    {"r": run_id, "e": environment_id})
    if not run:
        raise ApiError(404, "NOT_FOUND", "run not found in this environment")
    return run


def _highlights(plan: dict) -> list[str]:
    return list(plan["layers"]["proposed"].get("highlights", []))[:5]


# ---- routes ----------------------------------------------------------------------------------------


def build_router(service: str, stage_names: list[tuple[str, str]], pipeline: PipelineFn,
                 chat_handler: Callable[[RunContext, dict, str, list[dict], dict], dict],
                 excel_writer: Callable[[dict, dict], bytes],
                 prepare_params: Callable[[Settings, RunCreate], dict],
                 on_approved: Callable[[RunContext, dict, dict], dict] | None = None) -> APIRouter:
    """on_approved(ctx, plan, approval) runs after the approval row and the export are stored. It returns extra
    fields for the approval response (optimization: the memory row it added). A failure there is logged and audited,
    and never undoes the approval."""
    router = APIRouter(prefix=f"/api/{service}/v1", tags=[service])

    def ctx_for(run: dict, principal: Principal, request: Request) -> RunContext:
        settings = get_settings()
        return RunContext(settings, get_engine(settings), ObjectStore(settings), run, service,
                          principal.user_id, getattr(request.state, "request_id", None))

    @router.post("/runs", status_code=202)
    def create_run(body: RunCreate, request: Request, principal: Principal = Depends(current_principal)):
        settings = get_settings()
        engine = get_engine(settings)
        env = principal.active_environment_id
        upload = fetch_one(engine, "SELECT * FROM uploads WHERE upload_id = :u AND environment_id = :e",
                           {"u": body.upload_id, "e": env})
        if not upload:
            raise ApiError(404, "NOT_FOUND", "upload not found in this environment")
        if upload["service"] != service:
            raise ApiError(422, "VALIDATION_FAILED", "this upload belongs to another use case family")
        if upload["use_case_id"] != body.use_case_id:
            raise ApiError(422, "VALIDATION_FAILED", "upload was made for a different use case")
        case = get_use_case(settings, env, body.use_case_id, service)
        if upload["pii_status"] not in ("clean", "files_excluded"):
            raise ApiError(422, "PII_BLOCKED", "upload was blocked by the PII scan")
        run_id, trace_id = new_id("run"), new_id("trc")
        stages = initial_stages(stage_names)
        stages[0].update(status="done", started_at=now_iso(), finished_at=now_iso(),
                         detail=f"stored: {upload['filename']}")
        params = prepare_params(settings, body)
        execute(engine,
                "INSERT INTO runs (run_id, environment_id, service, use_case_id, upload_id, trace_id, status, stage, "
                "current_version, approval_status, error_code, error_message, provider_name, model, fallback, "
                "stages_json, params_json, export_uri, created_by, created_at, updated_at) VALUES (:id, :e, :s, :uc, "
                ":up, :tr, 'queued', NULL, 0, 'none', NULL, NULL, NULL, NULL, :fb, :st, :pj, NULL, :by, :t, :t)",
                {"id": run_id, "e": env, "s": service, "uc": body.use_case_id, "up": body.upload_id,
                 "tr": trace_id, "fb": False, "st": json.dumps(stages), "pj": json.dumps(params, default=str),
                 "by": principal.user_id, "t": now_iso()})
        run = _run_for(engine, run_id, env)
        add_link(engine, run_id, env, "run", run_id, "uses_input", "upload", body.upload_id, principal.user_id)
        ctx = ctx_for(run, principal, request)
        ctx.audit("run_started", "run", run_id, {"use_case_id": body.use_case_id, "upload_id": body.upload_id})
        launch(ctx, case, pipeline)
        return {"run_id": run_id, "trace_id": trace_id, "status": "queued", "use_case_id": body.use_case_id,
                "status_url": f"/api/{service}/v1/runs/{run_id}"}

    @router.get("/runs")
    def list_runs(principal: Principal = Depends(current_principal), limit: int = 50):
        engine = get_engine(get_settings())
        rows = fetch_all(engine, "SELECT * FROM runs WHERE environment_id = :e AND service = :s "
                                 "ORDER BY created_at DESC LIMIT :n",
                         {"e": principal.active_environment_id, "s": service, "n": min(max(limit, 1), 200)})
        return {"items": [run_view(r) for r in rows]}

    @router.get("/runs/{run_id}")
    def get_run(run_id: str, principal: Principal = Depends(current_principal)):
        run = _run_for(get_engine(get_settings()), run_id, principal.active_environment_id)
        return run_view(run)

    @router.get("/runs/{run_id}/plan")
    def get_plan(run_id: str, version: int | None = None, principal: Principal = Depends(current_principal),
                 request: Request = None):
        run = _run_for(get_engine(get_settings()), run_id, principal.active_environment_id)
        ctx = ctx_for(run, principal, request)
        target = version or run["current_version"]
        if target < 1:
            raise ApiError(404, "NOT_FOUND", "no plan yet for this run")
        plan = ctx.load_version(target)
        if plan is None:
            raise ApiError(404, "NOT_FOUND", "plan version not found")
        return plan

    @router.get("/runs/{run_id}/versions")
    def list_versions(run_id: str, principal: Principal = Depends(current_principal)):
        engine = get_engine(get_settings())
        _run_for(engine, run_id, principal.active_environment_id)
        rows = fetch_all(engine, "SELECT version, parent_version, change_request, valid, created_at, plan_sha256 "
                                 "FROM plan_versions WHERE run_id = :r ORDER BY version", {"r": run_id})
        return {"items": [{**r, "valid": bool(r["valid"])} for r in rows]}

    @router.get("/runs/{run_id}/chat")
    def get_chat(run_id: str, principal: Principal = Depends(current_principal)):
        engine = get_engine(get_settings())
        _run_for(engine, run_id, principal.active_environment_id)
        rows = fetch_all(engine, "SELECT message_id, role, content, layers_json, plan_version, regenerated, created_at "
                                 "FROM chat_messages WHERE run_id = :r ORDER BY created_at, message_id", {"r": run_id})
        for row in rows:
            row["layers"] = json.loads(row.pop("layers_json") or "null")
            row["regenerated"] = bool(row["regenerated"])
        return {"items": rows}

    @router.post("/runs/{run_id}/chat")
    def post_chat(run_id: str, body: ChatIn, request: Request, principal: Principal = Depends(current_principal)):
        settings = get_settings()
        engine = get_engine(settings)
        run = _run_for(engine, run_id, principal.active_environment_id)
        if run["status"] not in CHAT_READY_STATUSES or run["current_version"] < 1:
            raise ApiError(409, "STATE_CONFLICT", "chat opens when a plan is ready (succeeded or needs_review)",
                           {"status": run["status"]})
        ctx = ctx_for(run, principal, request)
        case = get_use_case(settings, principal.active_environment_id, run["use_case_id"], service)
        history = fetch_all(engine, "SELECT role, content FROM chat_messages WHERE run_id = :r "
                                    "ORDER BY created_at DESC, message_id DESC LIMIT 10", {"r": run_id})
        history.reverse()
        current = ctx.load_version(ctx.current_version())
        user_id = principal.user_id
        user_msg_id = new_id("msg")
        now = now_iso()
        execute(engine, "INSERT INTO chat_messages (message_id, run_id, environment_id, role, content, layers_json, "
                        "plan_version, regenerated, created_by, created_at) VALUES (:id, :r, :e, 'user', :c, NULL, "
                        ":pv, :rg, :by, :t)",
                {"id": user_msg_id, "r": run_id, "e": run["environment_id"], "c": body.message,
                 "pv": ctx.current_version(), "rg": False, "by": user_id, "t": now})
        result = chat_handler(ctx, case, body.message, history, current)
        assistant_id = new_id("msg")
        execute(engine, "INSERT INTO chat_messages (message_id, run_id, environment_id, role, content, layers_json, "
                        "plan_version, regenerated, created_by, created_at) VALUES (:id, :r, :e, 'assistant', :c, :lj, "
                        ":pv, :rg, :by, :t)",
                {"id": assistant_id, "r": run_id, "e": run["environment_id"], "c": result["reply"],
                 "lj": json.dumps(result["layers"], ensure_ascii=False), "pv": result["plan_version"],
                 "rg": bool(result["regenerated"]), "by": user_id, "t": now_iso()})
        conversation_id = f"conv-{run_id}"
        env_id = run["environment_id"]
        add_link(engine, run_id, env_id, "chat_message", user_msg_id, "replied_to", "chat_message", assistant_id, user_id)
        add_link(engine, run_id, env_id, "conversation", conversation_id, "replied_with", "chat_message", assistant_id, user_id)
        for call_id in result.get("llm_call_ids", []):
            add_link(engine, run_id, env_id, "chat_message", assistant_id, "answered_by", "llm_call", call_id, user_id)
        if result["regenerated"]:
            new_version = ctx.version_row(result["plan_version"])
            if new_version:
                add_link(engine, run_id, env_id, "chat_message", assistant_id, "created_version", "plan_version",
                         new_version["plan_version_id"], user_id)
        ctx.audit("chat_turn", "run", run_id, {"regenerated": result["regenerated"],
                                               "plan_version": result["plan_version"],
                                               "message_chars": len(body.message)})
        return {"message_id": assistant_id, "reply": result["reply"], "layers": result["layers"],
                "regenerated": result["regenerated"], "plan_version": result["plan_version"],
                "warnings": result.get("warnings", [])}

    @router.post("/runs/{run_id}/approval/preview")
    def approval_preview(run_id: str, principal: Principal = Depends(current_principal)):
        engine = get_engine(get_settings())
        run = _run_for(engine, run_id, principal.active_environment_id)
        if run["status"] != "succeeded":
            raise ApiError(409, "STATE_CONFLICT", "only a succeeded run can be approved", {"status": run["status"]})
        plan = _latest_valid_plan(engine, run, principal)
        channel_split = plan.get("channel_split")
        actions = plan.get("actions")
        return {
            "plan_version": plan["plan_meta"]["version"],
            "highlights": _highlights(plan),
            "budget": {"total": plan["budget"]["total"], "allocated": plan["budget"]["allocated"],
                       "unallocated": plan["budget"]["unallocated"]},
            "channel_split": channel_split,
            "actions_count": len(actions) if actions is not None else None,
            "warnings": plan["validation"].get("warnings", []),
        }

    @router.post("/runs/{run_id}/approval", status_code=201)
    def approve(run_id: str, body: ApprovalIn, request: Request, principal: Principal = Depends(current_principal)):
        settings = get_settings()
        engine = get_engine(settings)
        run = _run_for(engine, run_id, principal.active_environment_id)
        if run["status"] != "succeeded":
            raise ApiError(409, "STATE_CONFLICT", "only a succeeded run can be approved", {"status": run["status"]})
        if run["approval_status"] == "approved":
            raise ApiError(409, "STATE_CONFLICT", "this run is already approved")
        if body.plan_version != run["current_version"]:
            raise ApiError(409, "STALE_PLAN_VERSION", "a newer plan version exists; review it before approving",
                           {"latest_version": run["current_version"]})
        plan = _latest_valid_plan(engine, run, principal)
        ctx = ctx_for(run, principal, request)
        version_row = ctx.version_row(body.plan_version)
        approval_id = new_id("apr")
        execute(engine, "INSERT INTO approvals (approval_id, run_id, environment_id, plan_version, decision, "
                        "approved_by, plan_sha256, comment, approved_at) VALUES (:id, :r, :e, :v, 'approved', :by, "
                        ":sha, :c, :t)",
                {"id": approval_id, "r": run_id, "e": run["environment_id"], "v": body.plan_version,
                 "by": principal.user_id, "sha": version_row["plan_sha256"], "c": body.comment, "t": now_iso()})
        xlsx = excel_writer(plan, {"run_id": run_id, "trace_id": run["trace_id"],
                                   "approved_by": principal.username, "approved_at": now_iso(),
                                   "approval_id": approval_id, "use_case_id": run["use_case_id"],
                                   "plan_sha256": version_row["plan_sha256"]})
        uri = ctx.write_output(f"final_plan_{run_id}.xlsx", xlsx)
        ctx.set_status("succeeded", approval_status="approved", export_uri=uri)
        ctx.audit("plan_approved", "approval", approval_id, {"plan_version": body.plan_version,
                                                             "plan_sha256": version_row["plan_sha256"]})
        ctx.audit("export_created", "run", run_id, {"file": f"final_plan_{run_id}.xlsx"})
        add_link(engine, run_id, run["environment_id"], "plan_version", version_row["plan_version_id"], "approved_as", "approval", approval_id, principal.user_id)
        add_link(engine, run_id, run["environment_id"], "approval", approval_id, "exported_as", "export", f"final_plan_{run_id}.xlsx", principal.user_id)
        file_name = f"{service}_final_plan_{run_id}.xlsx"
        extra = {}
        if on_approved is not None:
            try:
                extra = on_approved(ctx, plan, {"approval_id": approval_id, "environment_id": run["environment_id"],
                                                "approved_by": principal.username, "comment": body.comment,
                                                "plan_version": body.plan_version}) or {}
            except Exception as exc:  # the approval stands; the follow-up failure is visible in log and audit
                log_event("on_approved_failed", run_id=run_id, error_type=type(exc).__name__)
                ctx.audit("post_approval_failed", "run", run_id, {"error_type": type(exc).__name__})
                extra = {"post_approval_error": "the follow-up step after approval failed; see the audit log"}
        return {"approval_id": approval_id, "plan_version": body.plan_version,
                "export": {"file_name": file_name, "download_url": f"/api/{service}/v1/runs/{run_id}/export"},
                **extra}

    @router.get("/runs/{run_id}/export")
    def export(run_id: str, request: Request, principal: Principal = Depends(current_principal)):
        engine = get_engine(get_settings())
        run = _run_for(engine, run_id, principal.active_environment_id)
        if run["approval_status"] != "approved" or not run.get("export_uri"):
            raise ApiError(409, "APPROVAL_REQUIRED", "approve the plan before downloading the Excel file")
        ctx = ctx_for(run, principal, request)
        data = ctx.read(run["export_uri"])
        ctx.audit("export_downloaded", "run", run_id, {"bytes": len(data)})
        file_name = f"{service}_final_plan_{run_id}.xlsx"
        return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{file_name}"'})

    return router


def _latest_valid_plan(engine: Engine, run: dict, principal: Principal) -> dict:
    row = fetch_one(engine, "SELECT valid, plan_uri FROM plan_versions WHERE run_id = :r AND version = :v",
                    {"r": run["run_id"], "v": run["current_version"]})
    if not row or not row["valid"]:
        raise ApiError(409, "STATE_CONFLICT", "the latest plan version is not valid; ask for a new version in chat")
    store = ObjectStore(get_settings())
    return json.loads(store.get(row["plan_uri"]).decode("utf-8"))


__all__ = ["RunContext", "NeedsReview", "build_router", "launch", "initial_stages", "load_use_cases"]


def recover_interrupted(service: str) -> int:
    """Runs left queued or running by a stopped process cannot finish: mark them failed with INTERRUPTED."""
    from sqlalchemy import text
    from platform_svc.common.settings import get_settings
    engine = get_engine(get_settings())
    with engine.begin() as conn:
        result = conn.execute(text(
            "UPDATE runs SET status = 'failed', error_code = 'INTERRUPTED', updated_at = :t, error_message = :m "
            "WHERE service = :s AND status IN ('queued', 'running')"),
            {"t": now_iso(), "s": service,
             "m": "the service stopped during this run; run it again from the upload"})
        count = result.rowcount
    if count:
        log_event("runs_recovered", service=service, count=count)
    return count
