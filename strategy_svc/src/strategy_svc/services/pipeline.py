"""Strategy pipeline: uploaded media brief to plan version 1 (doc/flowDetails/strategy_run_flow.md).

Stages after 'uploading' (which the route marks done): extracting_text, loading_context, calling_llm,
parsing_llm_output, validating, saved. The ML timing forecast (decision D-102) starts right after
extraction and runs in parallel with the playbook and memory load; its result joins the model payload. Three model
calls (decision D-066): the plan (evidence, matrix, justifications,
client split, layers); then, in parallel, the line items (one slot per line item) and the refined brief cells for the
decided matrix. Each call has one repair retry.
A plan that fails the code checks is saved as an invalid version and the run ends in needs_review.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from platform_svc.llm import LLMFailed, call_llm
from platform_svc.services.plan_runs import NeedsReview, RunContext

from ..ingest.brief_reader import ingest_brief
from ..ml import tool as ml_tool
from ..models.constants import PROMPT_VERSION
from . import mock_responder
from .config import StrategyConfig, strategy_config
from .context import load_playbook
from .memory import fetch, load_memory
from .payload import brief_changes_payload, line_items_payload, plan_payload, prompt_text
from .plan import _num, _split_pct, assemble, checks, line_item_errors, matrix_preview, parse_json, strategy_errors


class ModelOutputInvalid(Exception):
    def __init__(self, purpose: str, errors: list[str], call_ids: list[str]):
        super().__init__("; ".join(errors[:3]))
        self.purpose, self.errors, self.call_ids = purpose, errors, call_ids


def provider_info(result) -> dict:
    return {"name": result.provider, "model": result.model, "fallback": bool(result.fallback)}


def ask(ctx: RunContext, purpose: str, system: str, user_text: str, check: Callable[[dict], list[str]]):
    """One model call plus one repair retry. Returns (body, result, llm_call_ids). LLMFailed propagates."""
    calls: list[str] = []
    try:
        result = call_llm(ctx.settings, system, user_text, mock_responder.respond, purpose)
    except LLMFailed as exc:
        ctx.record_llm(purpose, PROMPT_VERSION, system, user_text, failure=exc)
        raise
    calls.append(ctx.record_llm(purpose, PROMPT_VERSION, system, user_text, result=result, output_text=result.text))
    body, errors = parse_json(result.text, check)
    if errors:
        repair = user_text + ("\n\nYour previous answer was rejected: " + "; ".join(errors[:8])
                              + ". Return the corrected answer as one JSON object with every required part.")
        result = call_llm(ctx.settings, system, repair, mock_responder.respond, purpose)
        calls.append(ctx.record_llm(purpose, PROMPT_VERSION, system, repair, result=result, output_text=result.text))
        body, errors = parse_json(result.text, check)
        if errors:
            raise ModelOutputInvalid(purpose, errors, calls)
    return body, result, calls


def generate_line_items(ctx: RunContext, ref: dict, brief_text: str, playbook_text: str, cfg: StrategyConfig,
                        body: dict, previous: list[dict] | None = None) -> tuple[list[dict], list[str]]:
    preview = matrix_preview(body, float(ref["total_budget"]), cfg)
    user_text = json.dumps(line_items_payload(ref, brief_text, playbook_text, cfg, body, preview, previous),
                           default=str, ensure_ascii=False)
    answer, _, calls = ask(ctx, "strategy_line_items", prompt_text("strategy_line_items.md"), user_text,
                           lambda b: line_item_errors(b.get("line_items"), cfg))
    return answer["line_items"], calls


def brief_change_errors(answer: dict, client_split: dict, preview: dict, cfg: StrategyConfig) -> list[str]:
    changes = answer.get("cell_changes")
    if not isinstance(changes, list):
        return ["cell_changes must be a list"]
    moved = [c for c in cfg.channels if client_split.get(c, 0) > 0
             and abs(sum(preview[f"{c}_{s}"]["pct"] for s in cfg.stages) - client_split[c]) > 1]
    if moved and not changes:
        return [f"the plan changes the budget of {', '.join(moved)}, which the brief already buys, so the brief's "
                "budget cells for it must change"]
    return []


def refine_brief(ctx: RunContext, ref: dict, brief_text: str, cfg: StrategyConfig, body: dict, client_split: dict,
                 previous: list[dict] | None = None) -> tuple[list[dict], list[str], list[str]]:
    """Third call. Returns (cell changes, llm call ids, warnings). An incomplete answer is a warning, not a failure."""
    preview = matrix_preview(body, float(ref["total_budget"]), cfg)
    user_text = json.dumps(brief_changes_payload(ref, brief_text, cfg, body, preview, client_split, previous),
                           default=str, ensure_ascii=False)
    try:
        answer, _, calls = ask(ctx, "strategy_brief_changes", prompt_text("strategy_brief_changes.md"), user_text,
                               lambda b: brief_change_errors(b, client_split, preview, cfg))
    except ModelOutputInvalid as exc:
        return [], exc.call_ids, [f"refined brief: {exc}"]
    return answer["cell_changes"], calls, []


def complete_plan(ctx: RunContext, ref: dict, brief_text: str, playbook_text: str, cfg: StrategyConfig, body: dict,
                  client_split: dict, previous_lines: list[dict] | None = None,
                  previous_changes: list[dict] | None = None) -> tuple[list[str], list[str]]:
    """Line items and refined brief cells for the decided matrix, asked in parallel. Fills body in place.

    Returns (llm call ids, warnings). ModelOutputInvalid from the line items propagates.
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        lines = pool.submit(generate_line_items, ctx, ref, brief_text, playbook_text, cfg, body, previous_lines)
        brief = pool.submit(refine_brief, ctx, ref, brief_text, cfg, body, client_split, previous_changes)
        changes, brief_calls, warnings = brief.result()
        body["line_items"], line_calls = lines.result()
    body["cell_changes"] = changes
    return line_calls + brief_calls, warnings


def resolve_total(ref: dict, body: dict, brief) -> None:
    """Code-read total first. Otherwise the model's total, only if the cell it names holds that number."""
    if ref["total_budget"]:
        return
    profile = body.get("brief_profile") or {}
    total, cell = _num(profile.get("total_budget")), str(profile.get("total_budget_cell") or "")
    if total and "!" in cell:
        sheet, address = cell.rsplit("!", 1)
        sheet = sheet.strip("'\"")
        if _num(brief.cell(sheet, address.replace("$", ""))) == total:
            ref["total_budget"] = total
            ref["profile"]["total_budget"] = total
            ref["profile"]["sources"]["total_budget"] = f"{sheet}!{address.upper()}"
            return
    raise NeedsReview("BUDGET_NOT_FOUND", "no total budget was found in the brief; add a 'Total budget' label and value")


def run_pipeline(ctx: RunContext, case: dict) -> None:
    cfg = strategy_config()
    ctx.start("extracting_text", "reading every worksheet into a data frame")
    upload, brief, profile = ingest_brief(ctx, len(cfg.io_keys), cfg.lines_per_io)
    cells = sum(len(s.cells) for s in brief.sheets)
    budget_note = (f"total budget {profile['total_budget']:,.2f} from {profile['sources']['total_budget']}"
                   if profile["total_budget"] else "total budget not found by label")
    ctx.done("extracting_text", f"{len(brief.sheets)} worksheets, {cells} cells; {budget_note}")

    ctx.start("loading_context", "playbook, historical memory and ML timing forecast (in parallel)")
    ml_args = ml_tool.args_from_brief(profile, brief)
    ml_future = ml_tool.submit(ml_args)
    playbook = load_playbook(cfg.playbook_file)
    brief_text = brief.text()
    memory = fetch(load_memory(cfg.memory_file), profile, brief_text, cfg.memory_max_rows)
    ml_forecast = ml_tool.collect(ml_future, args=ml_args)
    ref = {"profile": profile, "sheets": [s.summary() for s in brief.sheets], "total_budget": profile["total_budget"],
           "source_upload": upload, "memory": memory,
           "playbook": {"file": playbook["file"], "slides": playbook["slides"], "chars": playbook["chars"]},
           "ml_forecast": ml_forecast}
    ctx.update_params({"reference": ref})
    ctx.done("loading_context", f"playbook {playbook['slides']} slides; memory {len(memory['campaigns'])} campaigns "
                                f"({', '.join(memory['domains']) or 'no domain match'}); "
                                f"{ml_tool.stage_note(ml_forecast)}")

    ctx.start("calling_llm", f"provider {ctx.settings.llm_provider}: plan, then line items and refined brief")
    user_text = json.dumps(plan_payload(ref, brief_text, playbook["text"], cfg), default=str, ensure_ascii=False)
    try:
        body, result, _ = ask(ctx, "strategy_plan", prompt_text("strategy_plan.md"), user_text,
                              lambda b: strategy_errors(b, cfg))
        try:
            resolve_total(ref, body, brief)
        except NeedsReview:
            ctx.failed("calling_llm", "total budget not found")
            raise
        client = _split_pct(body.get("client_split"), cfg)
        _, brief_warnings = complete_plan(ctx, ref, brief_text, playbook["text"], cfg, body, client)
    except ModelOutputInvalid as exc:
        ctx.failed("calling_llm", f"{exc.purpose}: {exc}")
        raise NeedsReview("LLM_INVALID_OUTPUT", f"the {exc.purpose} answer missed required parts after one repair: "
                          + "; ".join(exc.errors[:3]))
    ctx.done("calling_llm", f"{result.provider}{' (fallback)' if result.fallback else ''}, model {result.model}")

    ctx.start("parsing_llm_output", "matrix to 100%, budgets from the total, cell changes against the file")
    plan, warnings = assemble(body, ref, brief, provider_info(result), ctx.run_id, cfg)
    warnings = brief_warnings + warnings
    ctx.update_params({"reference": ref, "ai_initial_split": plan["split_journey"]["current"],
                       "ai_initial_reasoning": plan["split_journey"]["current_reasoning"]})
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
                                                     "memory_campaigns": len(memory["campaigns"]),
                                                     "ml_timing": ml_forecast.get("status")})
