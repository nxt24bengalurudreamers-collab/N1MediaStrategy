"""Strategy pipeline: uploaded media brief to plan version 1 (doc/flowDetails/strategy_run_flow.md).

Stages after 'uploading' (which the route marks done): extracting_text, loading_context, calling_llm,
parsing_llm_output, validating, saved. One repair retry when the model output misses required parts. A plan that
fails the code checks is saved as an invalid version and the run ends in needs_review.
"""
from __future__ import annotations

import json

from platform_svc.llm import LLMFailed, call_llm
from platform_svc.services.plan_runs import NeedsReview, RunContext

from ..ingest.brief_reader import ingest_brief
from ..models.constants import PROMPT_VERSION
from . import mock_responder
from .config import strategy_config
from .context import load_playbook
from .memory import fetch, load_memory
from .payload import plan_payload, prompt_text
from .plan import _num, assemble, checks, parse_body


def provider_info(result) -> dict:
    return {"name": result.provider, "model": result.model, "fallback": bool(result.fallback)}


def resolve_total(ref: dict, body: dict, brief) -> None:
    """Code-read total first. Otherwise the model's total, only if the cell it names holds that number."""
    if ref["total_budget"]:
        return
    profile = body.get("brief_profile") or {}
    total, cell = _num(profile.get("total_budget")), str(profile.get("total_budget_cell") or "")
    if total and "!" in cell:
        sheet, address = cell.rsplit("!", 1)
        if _num(brief.cell(sheet.strip("'\""), address.replace("$", ""))) == total:
            ref["total_budget"] = total
            ref["profile"]["total_budget"] = total
            ref["profile"]["sources"]["total_budget"] = f"{sheet.strip(chr(39) + chr(34))}!{address.upper()}"
            return
    raise NeedsReview("BUDGET_NOT_FOUND", "no total budget was found in the brief; add a 'Total budget' label and value")


def call_and_parse(ctx: RunContext, system: str, user_text: str, purpose: str, cfg):
    """One model call plus one repair retry. Returns (body, result) or raises NeedsReview."""
    try:
        result = call_llm(ctx.settings, system, user_text, mock_responder.respond, purpose)
    except LLMFailed as exc:
        ctx.record_llm(purpose, PROMPT_VERSION, system, user_text, failure=exc)
        raise
    ctx.record_llm(purpose, PROMPT_VERSION, system, user_text, result=result, output_text=result.text)
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, {result.latency_ms} ms")
    ctx.start("parsing_llm_output", "JSON, 3x3 matrix, 15 justifications, line items per order")
    body, errors = parse_body(result.text, cfg)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected answer as one JSON object with every required key.")
        result = call_llm(ctx.settings, system, repair, mock_responder.respond, purpose)
        ctx.record_llm(purpose, PROMPT_VERSION, system, repair, result=result, output_text=result.text)
        body, errors = parse_body(result.text, cfg)
        if errors:
            ctx.failed("parsing_llm_output", "; ".join(errors[:3]))
            raise NeedsReview("LLM_INVALID_OUTPUT", "the model output missed required parts after one repair: "
                              + "; ".join(errors[:3]))
    return body, result


def run_pipeline(ctx: RunContext, case: dict) -> None:
    cfg = strategy_config()
    ctx.start("extracting_text", "reading every worksheet into a data frame")
    upload, brief, profile = ingest_brief(ctx, len(cfg.io_keys), cfg.lines_per_io)
    cells = sum(len(s.cells) for s in brief.sheets)
    budget_note = (f"total budget {profile['total_budget']:,.2f} from {profile['sources']['total_budget']}"
                   if profile["total_budget"] else "total budget not found by label")
    ctx.done("extracting_text", f"{len(brief.sheets)} worksheets, {cells} cells; {budget_note}")

    ctx.start("loading_context", "playbook and historical memory")
    playbook = load_playbook(cfg.playbook_file)
    brief_text = brief.text()
    memory = fetch(load_memory(cfg.memory_file), profile, brief_text, cfg.memory_max_rows)
    ref = {"profile": profile, "sheets": [s.summary() for s in brief.sheets], "total_budget": profile["total_budget"],
           "source_upload": upload, "memory": memory,
           "playbook": {"file": playbook["file"], "slides": playbook["slides"], "chars": playbook["chars"]}}
    ctx.update_params({"reference": ref})
    ctx.done("loading_context", f"playbook {playbook['slides']} slides; memory {len(memory['campaigns'])} campaigns "
                                f"({', '.join(memory['domains']) or 'no domain match'})")

    system = prompt_text("strategy_plan.md")
    user_text = json.dumps(plan_payload(ref, brief_text, playbook["text"], cfg), default=str, ensure_ascii=False)
    ctx.start("calling_llm", f"provider {ctx.settings.llm_provider}")
    body, result = call_and_parse(ctx, system, user_text, "strategy_plan", cfg)
    try:
        resolve_total(ref, body, brief)
    except NeedsReview:
        ctx.failed("parsing_llm_output", "total budget not found")
        raise
    plan, warnings = assemble(body, ref, brief, provider_info(result), ctx.run_id, cfg)
    ctx.update_params({"reference": ref, "ai_initial_split": plan["split_journey"]["current"]})
    ctx.done("parsing_llm_output", f"{len(plan['insertion_orders'])} insertion orders, "
                                   f"{sum(len(io['line_items']) for io in plan['insertion_orders'])} line items, "
                                   f"{len(plan['refined_brief']['cell_changes'])} brief cells changed")

    ctx.start("validating", "budget, total budget cell, counts, justification length")
    blocking, check_warnings = checks(plan, cfg)
    warnings += check_warnings
    valid = blocking is None
    validation = {"schema_valid": True, "budget_check": valid or blocking[0] != "BUDGET_EXCEEDED",
                  "grounding_check": valid or blocking[0] != "BUDGET_CHANGED", "warnings": warnings}
    version = ctx.save_version(plan, valid=valid, validation=validation)
    if not valid:
        ctx.failed("validating", blocking[1])
        raise NeedsReview(blocking[0], blocking[1])
    ctx.done("validating", f"{len(warnings)} warning(s)")
    ctx.start("saved", f"plan v{version}")
    ctx.done("saved", f"plan v{version} stored")
    ctx.set_status("succeeded", stage="saved", provider=result.provider, model=result.model, fallback=result.fallback)
    ctx.audit("plan_generated", "run", ctx.run_id, {"version": version, "provider": result.provider,
                                                     "fallback": result.fallback,
                                                     "memory_campaigns": len(memory["campaigns"])})
