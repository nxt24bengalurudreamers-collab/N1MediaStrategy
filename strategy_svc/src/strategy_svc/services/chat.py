"""Chat turn for a strategy run: answer a question, or regenerate the plan for a change request (decision D-033).

A question returns the answer with no new version. A change request that passes the plan contract and the code
checks is saved as the next version. A change request that fails leaves the current version in place.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import ApiError
from platform_svc.llm import LLMFailed, call_llm, extract_json
from platform_svc.schemas.plan_contract import chat_schema, schema_errors

from ..models.brief_facts import BriefFacts
from ..models.constants import PROMPT_VERSION
from . import mock_responder
from .assembly import parse_and_assemble, provider_info
from .checks import checks
from .payload import chat_payload, prompt_text


def run_chat(ctx, case: dict, message: str, history: list[dict], current: dict) -> dict:
    settings = ctx.settings
    facts = BriefFacts.from_brief(ctx.params["brief"], ctx.run_id, ctx.env)
    system = prompt_text("strategy_chat.md")
    user_text = json.dumps(chat_payload(ctx, message, history, current), default=str, ensure_ascii=False)
    try:
        result = call_llm(settings, system, user_text, mock_responder.respond, "strategy_chat")
    except LLMFailed as exc:
        ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, failure=exc)
        raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
    ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    current_version = current["plan_meta"]["version"]
    try:
        answer = extract_json(result.text)
        errors = schema_errors(chat_schema(), answer)
    except (ValueError, json.JSONDecodeError):
        errors = ["not JSON"]
    if errors:
        return {"reply": "The answer could not be used, so the plan is unchanged. Please ask again in other words.",
                "layers": {"observed": [], "analysed": [], "proposed": [], "justified": []},
                "regenerated": False, "plan_version": current_version, "warnings": ["invalid_chat_output"]}
    layers = answer["layers"]
    if not answer["regenerate_plan"]:
        return {"reply": answer["reply"], "layers": layers, "regenerated": False,
                "plan_version": current_version, "warnings": []}

    ref = ctx.params["reference"]
    ref["_total"] = facts.total_budget
    plan, errors = parse_and_assemble(json.dumps(answer["plan"]), ref, provider_info(result), ctx.run_id)
    if plan is None:
        return {"reply": answer["reply"] + " (The new plan failed validation; the previous version stays current.)",
                "layers": layers, "regenerated": False, "plan_version": current_version,
                "warnings": errors[:3]}
    plan["plan_meta"]["provider"] = {"name": result.provider, "model": result.model, "fallback": result.fallback,
                                     "prompt_version": PROMPT_VERSION}
    blocking, warnings, grounding_ok = checks(plan, facts.brief)
    valid = blocking is None and grounding_ok
    validation = {"schema_valid": True, "budget_check": blocking is None or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": grounding_ok, "warnings": warnings}
    version = ctx.save_version(plan, valid=valid, validation=validation, change_request=message[:200],
                               parent_version=current_version)
    if valid:
        ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model,
                       fallback=result.fallback)
    else:
        ctx.set_status("needs_review", error_code=blocking[0] if blocking else "GROUNDING_FAILED",
                       error_message=blocking[1] if blocking else "grounding failed")
    return {"reply": answer["reply"], "layers": layers, "regenerated": True, "plan_version": version,
            "warnings": (warnings + ([blocking[1]] if blocking else []))[:6]}
