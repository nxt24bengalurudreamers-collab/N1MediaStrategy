"""Review and approval chat for an optimization run (doc/architecture/12 section 7.3).

The planner asks a question or a change. The model answers in the four layers. It returns a new plan only when the
planner asked for a change. A new plan goes through the same assembly and code checks as the first plan. A failing
plan is saved as invalid, the previous version stays the one the approval uses, and the chat reply says so.

The reply carries llm_call_ids (every model call of the turn) so the trace can link the reply to its calls.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import ApiError
from platform_svc.llm import LLMFailed, call_llm, extract_json
from platform_svc.schemas.plan_contract import chat_schema, schema_errors
from platform_svc.services.plan_runs import RunContext
from platform_svc.services.trace import add_link

from ..models.constants import PROMPT_VERSION
from .assembly import assembly_reference, parse_and_assemble, provider_info
from .checks import checks
from .mock_responder import respond as mock_respond
from .payload import build_payload, read_prompt


def known_line_ids(params: dict) -> list[str]:
    return [li["line_item_id"] for io in params["reference"].get("insertion_orders", []) for li in io["line_items"]]


def run_chat(ctx: RunContext, case: dict, message: str, history: list[dict], current: dict) -> dict:
    settings = ctx.settings
    system = read_prompt("optimization_chat.md")
    payload = build_payload("optimization_chat", ctx.params, settings)
    payload["user_message"] = message
    payload["history"] = history
    payload["current_plan"] = {
        "version": current["plan_meta"]["version"],
        "summary": current["layers"]["proposed"]["summary"],
        "actions": current["actions"],
        "insertion_orders": current.get("insertion_orders"),
        "justified": current["layers"]["justified"],
    }
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    call_ids: list[str] = []
    try:
        result = call_llm(settings, system, user_text, mock_respond, "optimization_chat")
    except LLMFailed as exc:
        ctx.record_llm("optimization_chat", PROMPT_VERSION, system, user_text, failure=exc)
        raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
    call_ids.append(ctx.record_llm("optimization_chat", PROMPT_VERSION, system, user_text, result=result,
                                   output_text=result.text))
    current_version = current["plan_meta"]["version"]
    try:
        answer = extract_json(result.text)
        errors = schema_errors(chat_schema(), answer)
    except (ValueError, json.JSONDecodeError):
        errors = ["not JSON"]
    if errors:
        return {"reply": "The answer could not be used, so the plan is unchanged. Please ask again in other words.",
                "layers": {"observed": [], "analysed": [], "proposed": [], "justified": []},
                "regenerated": False, "plan_version": current_version, "warnings": ["invalid_chat_output"],
                "llm_call_ids": call_ids}
    layers = answer["layers"]
    if not answer["regenerate_plan"]:
        return {"reply": answer["reply"], "layers": layers, "regenerated": False,
                "plan_version": current_version, "warnings": [], "llm_call_ids": call_ids}
    plan, errors = parse_and_assemble(json.dumps(answer["plan"]), assembly_reference(ctx.params),
                                      provider_info(result), ctx.run_id)
    if plan is None:
        return {"reply": answer["reply"] + " (The new plan failed validation; the previous version stays current.)",
                "layers": layers, "regenerated": False, "plan_version": current_version, "warnings": errors[:3],
                "llm_call_ids": call_ids}
    blocking, warnings, grounding_ok = checks(plan, ctx.params["analysis"], settings, known_line_ids(ctx.params))
    valid = blocking is None and grounding_ok
    validation = {"schema_valid": True, "budget_check": blocking is None or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": grounding_ok, "warnings": warnings}
    version = ctx.save_version(plan, valid=valid, validation=validation, change_request=message[:200],
                               parent_version=current_version)
    version_row = ctx.version_row(version)
    if version_row:
        add_link(ctx.engine, ctx.run_id, ctx.env, "plan_version", version_row["plan_version_id"], "produced_by",
                 "llm_call", call_ids[-1], ctx.actor_id)
    if valid:
        ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model,
                       fallback=result.fallback)
    else:
        ctx.set_status("needs_review", error_code=blocking[0] if blocking else "GROUNDING_FAILED",
                       error_message=blocking[1] if blocking else "grounding failed")
    return {"reply": answer["reply"], "layers": layers, "regenerated": True, "plan_version": version,
            "warnings": (warnings + ([blocking[1]] if blocking else []))[:6], "llm_call_ids": call_ids}
