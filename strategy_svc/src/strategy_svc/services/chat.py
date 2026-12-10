"""Review and approval chat for a strategy run: answer, or regenerate the plan (doc/data/strategy_brief_refinement_v1.md section 6).

A question returns the answer with no new version. A change request whose plan passes the checks becomes the next
version. `split_journey.ai_initial` stays the version-1 split, so the client -> AI -> final story is kept.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import ApiError
from platform_svc.llm import LLMFailed, call_llm, extract_json
from platform_svc.schemas.plan_contract import chat_schema, schema_errors

from ..ingest.brief_reader import read_brief
from ..models.constants import PROMPT_VERSION
from . import mock_responder
from .config import strategy_config
from .context import load_playbook
from .payload import chat_payload, prompt_text
from .pipeline import provider_info
from .plan import assemble, body_errors, checks

EMPTY_LAYERS = {"observed": [], "analysed": [], "proposed": [], "justified": []}


def run_chat(ctx, case: dict, message: str, history: list[dict], current: dict) -> dict:
    cfg = strategy_config()
    ref = ctx.params["reference"]
    brief = read_brief(ctx.read, ref["source_upload"])
    playbook = load_playbook(cfg.playbook_file)
    system = prompt_text("strategy_chat.md")
    user_text = json.dumps(chat_payload(ref, brief.text(), playbook["text"], cfg, message, history, current),
                           default=str, ensure_ascii=False)
    try:
        result = call_llm(ctx.settings, system, user_text, mock_responder.respond, "strategy_chat")
    except LLMFailed as exc:
        ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, failure=exc)
        raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
    call_id = ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    current_version = current["plan_meta"]["version"]
    base = {"regenerated": False, "plan_version": current_version, "llm_call_ids": [call_id]}
    try:
        answer = extract_json(result.text)
        errors = schema_errors(chat_schema(), answer)
    except (ValueError, json.JSONDecodeError):
        answer, errors = None, ["not JSON"]
    if errors:
        return {**base, "reply": "The answer could not be used, so the plan is unchanged. Please ask again in "
                                 "other words.", "layers": EMPTY_LAYERS, "warnings": ["invalid_chat_output"]}
    layers = answer["layers"]
    if not answer["regenerate_plan"]:
        return {**base, "reply": answer["reply"], "layers": layers, "warnings": []}

    errors = body_errors(answer["plan"], cfg)
    if errors:
        return {**base, "reply": answer["reply"] + " (The new plan was incomplete, so the current version stays.)",
                "layers": layers, "warnings": errors[:3]}
    plan, warnings = assemble(answer["plan"], ref, brief, provider_info(result), ctx.run_id, cfg,
                              ai_initial=ctx.params.get("ai_initial_split"), client=current["split_journey"]["client"])
    blocking, check_warnings = checks(plan, cfg)
    warnings += check_warnings
    valid = blocking is None
    validation = {"schema_valid": True, "budget_check": valid or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": valid or blocking[0] != "BUDGET_CHANGED", "warnings": warnings}
    version = ctx.save_version(plan, valid=valid, validation=validation, change_request=message[:200],
                               parent_version=current_version)
    if valid:
        ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model,
                       fallback=result.fallback)
    else:
        ctx.set_status("needs_review", error_code=blocking[0], error_message=blocking[1])
    return {**base, "reply": answer["reply"], "layers": layers, "regenerated": True, "plan_version": version,
            "warnings": (warnings + ([blocking[1]] if blocking else []))[:6]}
