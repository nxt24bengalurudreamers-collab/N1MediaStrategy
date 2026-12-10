"""Review and approval chat for an optimization v1 run (doc/data/optimization_v1_pipeline.md section 8).

The planner asks why, pushes back on a layer, or adds real-time context (client discussion, own judgement). The
model answers in the four layers. When the planner asks for a change, the model returns a new body that goes through
the same assembly and checks as the first proposal and is saved as a new plan version (parent = current). A failing
version is saved as invalid and the run moves to needs_review; the reply says so.
"""
from __future__ import annotations

import json

from platform_svc.common.helpers import ApiError
from platform_svc.llm import LLMFailed, call_llm, extract_json
from platform_svc.schemas.plan_contract import chat_schema, schema_errors
from platform_svc.services.playbook import read_playbook
from platform_svc.services.plan_runs import RunContext

from ..config import optimization_config, resolve
from .mock_responder import respond as mock_respond
from .payload import build_payload, read_prompt
from .pipeline import provider_info, save_plan
from .proposal import PROMPT_VERSION, assemble, body_errors, body_from_plan, strict_context

EMPTY_LAYERS = {"observed": [], "analysed": [], "proposed": [], "justified": []}


def run_chat(ctx: RunContext, case: dict, message: str, history: list[dict], current: dict) -> dict:
    settings, cfg = ctx.settings, optimization_config()
    ref = ctx.params["reference"]
    playbook = read_playbook(resolve(cfg.playbook_file))
    system = read_prompt("optimization_chat.md")
    payload = build_payload("optimization_chat", ref, playbook["text"][:cfg.playbook_max_chars], cfg, settings)
    payload["user_message"] = message
    payload["history"] = history
    payload["current_plan"] = {
        "version": current["plan_meta"]["version"], "verdict": current["verdict"]["level"],
        "headline": current["verdict"]["headline"], "reasoning": current["reasoning"]["lines"],
        "allocation": [{"line_item_id": li["line_item_id"], "name": li["name"], "new_remaining": li["new_remaining"],
                        "settings_changes": li["settings_changes"]}
                       for io in current["proposal"]["insertion_orders"] for li in io["line_items"]],
        "dimension_actions": current["proposal"]["dimension_actions"],
    }
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    try:
        result = call_llm(settings, system, user_text, mock_respond, "optimization_chat")
    except LLMFailed as exc:
        ctx.record_llm("optimization_chat", PROMPT_VERSION, system, user_text, failure=exc)
        raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
    call_ids = [ctx.record_llm("optimization_chat", PROMPT_VERSION, system, user_text, result=result,
                               output_text=result.text)]
    current_version = current["plan_meta"]["version"]
    try:
        answer = extract_json(result.text)
        errors = schema_errors(chat_schema(), answer)
    except (ValueError, json.JSONDecodeError):
        errors = ["not JSON"]
    if errors:
        return {"reply": "The answer could not be used, so the plan is unchanged. Please ask again in other words.",
                "layers": EMPTY_LAYERS, "regenerated": False, "plan_version": current_version,
                "warnings": ["invalid_chat_output"], "llm_call_ids": call_ids}
    layers = answer["layers"]
    if not answer["regenerate_plan"]:
        return {"reply": answer["reply"], "layers": layers, "regenerated": False, "plan_version": current_version,
                "warnings": [], "llm_call_ids": call_ids}
    known = {l["line_item_id"] for l in ref["analysis"]["line_items"]}
    remaining = payload["constraints"]["remaining_budget_to_allocate"]
    carried = body_from_plan(current)
    baseline, failing = strict_context(ref["analysis"])

    def complete(raw) -> dict:
        """Blocks the chat answer left out are carried over from the current version; the planner's message is
        added to the reasoning so the change stays explainable."""
        if not isinstance(raw, dict):
            return raw
        out = dict(raw)
        for key in ("analysis_summary", "verdict", "reasoning"):
            if not isinstance(out.get(key), dict) or body_errors({**carried, key: out[key]}, known, cfg):
                out[key] = carried[key]
        if isinstance(out.get("proposal"), dict) and isinstance(out["proposal"].get("line_items"), list):
            given = {str(li.get("line_item_id", "")).strip() for li in out["proposal"]["line_items"]
                     if isinstance(li, dict)}
            out["proposal"] = {**out["proposal"], "line_items": out["proposal"]["line_items"] + [
                li for li in carried["proposal"]["line_items"] if li["line_item_id"] not in given]}
        reasoning = dict(out["reasoning"])
        note = f"Planner input (review chat): {message[:300]}"
        if note not in reasoning.get("lines", []):
            reasoning["lines"] = [note] + list(reasoning.get("lines") or [])[:9]
        out["reasoning"] = reasoning
        return out

    body = complete(answer["plan"] or {})
    problems = body_errors(body, known, cfg, remaining, baseline) if isinstance(body, dict) \
        else ["plan is not an object"]
    if problems:   # one repair turn, then a lenient check (code rescales with a warning)
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(problems[:6])
                              + ". Return the corrected JSON object (reply, layers, regenerate_plan, plan).")
        try:
            result = call_llm(settings, system, repair, mock_respond, "optimization_chat")
        except LLMFailed as exc:
            ctx.record_llm("optimization_chat", PROMPT_VERSION, system, repair, failure=exc)
            raise ApiError(502, exc.code, "the model did not answer; the plan is unchanged")
        call_ids.append(ctx.record_llm("optimization_chat", PROMPT_VERSION, system, repair, result=result,
                                       output_text=result.text))
        try:
            fixed = extract_json(result.text)
            if not schema_errors(chat_schema(), fixed) and fixed.get("regenerate_plan"):
                answer, layers, body = fixed, fixed["layers"], complete(fixed["plan"] or {})
        except (ValueError, json.JSONDecodeError):
            pass
        problems = body_errors(body, known, cfg) if isinstance(body, dict) else ["plan is not an object"]
    if problems:
        return {"reply": answer["reply"] + " (The new proposal was incomplete; the previous version stays current.)",
                "layers": layers, "regenerated": False, "plan_version": current_version, "warnings": problems[:3],
                "llm_call_ids": call_ids}
    current_amounts = {li["line_item_id"]: li["new_remaining"] for io in current["proposal"]["insertion_orders"]
                       for li in io["line_items"]}
    plan, warnings = assemble(body, ref, provider_info(result), ctx.run_id, cfg, settings, defaults=current_amounts)
    plan["planner_inputs"] = (current.get("planner_inputs") or []) + [message[:1000]]
    version, blocking, warnings = save_plan(ctx, plan, warnings, call_ids, change_request=message[:200],
                                            parent_version=current_version)
    if blocking:
        ctx.set_status("needs_review", error_code=blocking[0], error_message=blocking[1])
    else:
        ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model,
                       fallback=result.fallback)
    ctx.audit("plan_regenerated", "run", ctx.run_id, {"version": version, "parent_version": current_version,
                                                       "verdict": plan["verdict"]["level"], "valid": blocking is None})
    return {"reply": answer["reply"], "layers": layers, "regenerated": True, "plan_version": version,
            "warnings": (warnings + ([blocking[1]] if blocking else []))[:6], "llm_call_ids": call_ids}
