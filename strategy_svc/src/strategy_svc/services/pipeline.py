"""Strategy pipeline: uploaded brief to a saved plan version (doc/flowDetails/strategy_run_flow.md).

Stages after 'uploading' (which the route marks done): extracting_text, calling_llm, parsing_llm_output, validating,
saved. One repair retry when the model output fails the plan contract. A plan that fails the code checks is saved
as an invalid version and the run ends in needs_review.
"""
from __future__ import annotations

import json

from platform_svc.llm import LLMFailed, call_llm
from platform_svc.services.plan_runs import NeedsReview, RunContext
from platform_svc.common.settings import PROJECT_ROOT

from ..ingest.brief_reader import ingest_brief
from ..models.constants import PROMPT_VERSION
from . import mock_responder
from .assembly import parse_and_assemble, provider_info
from .checks import checks
from .facts import _json_safe, build_reference
from .payload import base_payload, prompt_text


def run_pipeline(ctx: RunContext, case: dict) -> None:
    settings = ctx.settings
    ctx.start("extracting_text", "reading the brief workbook")
    upload, brief, facts = ingest_brief(ctx)
    priors = json.loads((PROJECT_ROOT / settings.channel_mix_priors_file).read_text(encoding="utf-8"))
    ref = build_reference(brief, upload, priors, settings)
    ctx.update_params({"brief": facts.brief, "reference": _json_safe(ref), "priors": priors})
    ctx.done("extracting_text", f"{len(brief['ios'])} insertion orders, {len(brief['line_items'])} line items, "
                                f"{len(ref['layers']['observed']['items'])} observed facts")

    system = prompt_text("strategy_plan.md")
    payload = base_payload(ctx, "strategy_plan")
    payload["output_schema_name"] = "plan.v1"
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    ctx.start("calling_llm", f"provider {settings.llm_provider}")
    try:
        result = call_llm(settings, system, user_text, mock_responder.respond, "strategy_plan")
    except LLMFailed as exc:
        ctx.record_llm("strategy_plan", PROMPT_VERSION, system, user_text, failure=exc)
        raise
    ctx.record_llm("strategy_plan", PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, {result.latency_ms} ms")

    ctx.start("parsing_llm_output", "checking JSON and the plan schema")
    provider = provider_info(result)
    plan, errors = parse_and_assemble(result.text, ref, provider, ctx.run_id)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected plan body as one JSON object only.")
        result2 = call_llm(settings, system, repair, mock_responder.respond, "strategy_plan")
        ctx.record_llm("strategy_plan", PROMPT_VERSION, system, repair, result=result2, output_text=result2.text)
        result, provider = result2, provider_info(result2)
        plan, errors = parse_and_assemble(result2.text, ref, provider, ctx.run_id)
        if errors:
            ctx.failed("parsing_llm_output", "; ".join(errors[:3]))
            raise NeedsReview("LLM_INVALID_OUTPUT", "the model output did not match the plan contract after one repair")
    ctx.done("parsing_llm_output", "valid plan body")

    ctx.start("validating", "budget, flight dates, identifiers")
    blocking, warnings, grounding_ok = checks(plan, facts.brief)
    validation = {"schema_valid": True, "budget_check": blocking is None or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": grounding_ok, "warnings": warnings}
    valid = blocking is None and grounding_ok
    version = ctx.save_version(plan, valid=valid, validation=validation)
    if not valid:
        ctx.failed("validating", blocking[1] if blocking else "grounding failed")
        raise NeedsReview(blocking[0] if blocking else "GROUNDING_FAILED", blocking[1] if blocking else "grounding failed")
    ctx.done("validating", f"{len(warnings)} warning(s)")
    ctx.start("saved", f"plan v{version}")
    ctx.done("saved", f"plan v{version} stored")
    ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model, fallback=result.fallback)
    ctx.audit("plan_generated", "run", ctx.run_id, {"version": version, "provider": result.provider,
                                                     "fallback": result.fallback})
