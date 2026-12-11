"""Review and approval chat for a strategy run: answer, or regenerate the plan (doc/data/strategy_brief_refinement_v1.md section 6).

A question returns the answer with no new version. A change request returns a new plan body (no line items, no brief
cells); code then asks for the line items and the refined brief cells of the new matrix (decision D-066). A plan that passes the checks becomes the next
version. `split_journey.ai_initial` stays the version-1 split and the client split is kept, so the client -> AI ->
final story holds.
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
from .payload import chat_payload, current_plan_for_prompt, prompt_text
from .pipeline import ModelOutputInvalid, complete_plan, provider_info
from .plan import apply_requested_totals, as_text, assemble, checks, strategy_errors

EMPTY_LAYERS = {"observed": [], "analysed": [], "proposed": [], "justified": []}


def _strings(value) -> list[str]:
    """A reply layer as a list of strings. Models sometimes send the plan's object shape here."""
    if value is None:
        return []
    if isinstance(value, dict):
        return [f"{k}: {as_text(v)}" for k, v in value.items() if as_text(v)]
    if isinstance(value, list):
        return [as_text(v) for v in value if as_text(v)]
    return [str(value)]


def normalise_reply(answer: dict) -> dict:
    layers = answer.get("layers")
    if isinstance(layers, dict):
        answer["layers"] = {name: _strings(layers.get(name)) for name in EMPTY_LAYERS}
    return answer


def run_chat(ctx, case: dict, message: str, history: list[dict], current: dict) -> dict:
    cfg = strategy_config()
    ref = ctx.params["reference"]
    brief = read_brief(ctx.read, ref["source_upload"])
    brief_text = brief.text()
    playbook = load_playbook(cfg.playbook_file)
    system = prompt_text("strategy_chat.md")
    user_text = json.dumps(chat_payload(ref, brief_text, playbook["text"], cfg, message, history, current),
                           default=str, ensure_ascii=False)
    try:
        result = call_llm(ctx.settings, system, user_text, mock_responder.respond, "strategy_chat")
    except LLMFailed as exc:
        ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, failure=exc)
        raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
    call_ids = [ctx.record_llm("strategy_chat", PROMPT_VERSION, system, user_text, result=result,
                               output_text=result.text)]
    current_version = current["plan_meta"]["version"]
    base = {"regenerated": False, "plan_version": current_version, "llm_call_ids": call_ids}
    try:
        answer = normalise_reply(extract_json(result.text))
        errors = schema_errors(chat_schema(), answer)
    except (ValueError, json.JSONDecodeError):
        answer, errors = None, ["not JSON"]
    if errors:
        return {**base, "reply": "The answer could not be used, so the plan is unchanged. Please ask again in "
                                 "other words.", "layers": EMPTY_LAYERS, "warnings": ["invalid_chat_output"]}
    layers = answer["layers"]
    if not answer["regenerate_plan"]:
        return {**base, "reply": answer["reply"], "layers": layers, "warnings": []}

    body = answer["plan"]
    errors = strategy_errors(body, cfg)
    if errors:
        return {**base, "reply": answer["reply"] + " (The new plan was incomplete, so the current version stays.)",
                "layers": layers, "warnings": errors[:3]}
    totals_note = apply_requested_totals(body, cfg)
    earlier = (current.get("timing") or {}).get("recommendation") or {}
    if not isinstance(body.get("timing_recommendation"), dict) and earlier.get("source") == "strategy_model_using_ml":
        body["timing_recommendation"] = {k: v for k, v in earlier.items() if k != "source"}   # keep the timing
    try:
        previous = current_plan_for_prompt(current)
        client = {k: v for k, v in current["split_journey"]["client"].items() if k != "basis"}
        more_calls, brief_warnings = complete_plan(ctx, ref, brief_text, playbook["text"], cfg, body, client,
                                                   previous["line_items"], previous["cell_changes"])
        call_ids += more_calls
    except ModelOutputInvalid as exc:
        call_ids += exc.call_ids
        return {**base, "reply": answer["reply"] + " (The line items for the new split were incomplete, so the "
                                                   "current version stays.)", "layers": layers,
                "warnings": exc.errors[:3]}
    except LLMFailed as exc:
        raise ApiError(502, exc.code, "the model did not answer for the line items; the plan is unchanged")
    plan, warnings = assemble(body, ref, brief, provider_info(result), ctx.run_id, cfg,
                              ai_initial=ctx.params.get("ai_initial_split"), client=current["split_journey"]["client"],
                              ai_initial_reasoning=ctx.params.get("ai_initial_reasoning"))
    warnings = brief_warnings + warnings
    blocking, check_warnings = checks(plan, cfg)
    warnings += check_warnings
    if totals_note:
        plan["layers"]["analysed"]["planner_channel_totals"] = totals_note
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
    return {**base, "llm_call_ids": call_ids, "reply": answer["reply"], "layers": layers, "regenerated": True,
            "plan_version": version, "warnings": (warnings + ([blocking[1]] if blocking else []))[:6]}
