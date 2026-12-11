"""strategy_plan.v2: check the model body, set the money in code, build the four layers (decisions D-059, D-063, D-065).

The model proposes percentages, line-item shares, cell changes and all the reasoning. Code normalises the 3x3 matrix
to 100%, turns it into budgets that add to the brief total exactly, splits each insertion order into its line items,
reads the original value of every changed cell from the file, and runs the blocking checks.
"""
from __future__ import annotations

import json
import re

from platform_svc.common.helpers import new_id, now_iso
from platform_svc.llm import extract_json

from ..ml.tool import plan_section
from ..models.constants import PROMPT_VERSION, SCHEMA_VERSION, TOLERANCE
from .config import StrategyConfig

TEXT_FIELDS = ("name", "geography", "device", "creative", "justification")


def _num(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = re.sub(r"[^\d.\-]", "", value)
        try:
            return float(cleaned) if cleaned not in ("", "-", ".") else None
        except ValueError:
            return None
    return None


def _lower_keys(value):
    return {str(k).strip().lower(): v for k, v in value.items()} if isinstance(value, dict) else value


def as_text(value) -> str:
    """A justification may come as text, or as named one-sentence slots that code joins into one paragraph.

    Slots make smaller models write every part of the reasoning (decision D-067).
    """
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        parts = []
        for item in value:
            s = as_text(item).strip()
            if s:
                parts.append(s if s[-1] in ".!?" else s + ".")
        return " ".join(parts)
    return "" if value is None else str(value).strip()


def sentences(text: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if len(s.strip()) > 3])


# ---- body checks (before any money is set) -------------------------------------------------------------
def strategy_errors(body: dict, cfg: StrategyConfig) -> list[str]:
    """Checks the plan part of the body: matrix, 15 justifications, cell changes, layers (not the line items)."""
    errors: list[str] = []
    matrix = _lower_keys(body.get("matrix_pct"))
    if not isinstance(matrix, dict):
        return ["matrix_pct must be an object {channel: {stage: percent}}"]
    for ch in cfg.channels:
        row = _lower_keys(matrix.get(ch))
        if not isinstance(row, dict):
            errors.append(f"matrix_pct.{ch} is missing")
            continue
        for st in cfg.stages:
            v = _num(row.get(st))
            if v is None or v < 0:
                errors.append(f"matrix_pct.{ch}.{st} must be a number >= 0")
    if not errors:
        total = sum(_num(_lower_keys(matrix[c])[s]) for c in cfg.channels for s in cfg.stages)
        if total <= 0:
            errors.append("matrix_pct adds to 0")
        elif abs(total - 100) > 1 and not body.get("requested_channel_totals"):
            # Code would rescale the cells, and the justifications would then quote numbers the plan does not have.
            errors.append(f"matrix_pct adds to {total:g}, not 100; give the 9 percentages that add to 100 and "
                          "quote those numbers in the justifications")
    just = _lower_keys(body.get("matrix_justification"))
    if not isinstance(just, dict):
        errors.append("matrix_justification must be an object with one text per cell and per total")
    else:
        missing = [k for k in cfg.io_keys + cfg.total_keys if not as_text(just.get(k))]
        if missing:
            errors.append(f"matrix_justification is missing: {', '.join(missing)}")
    if not isinstance(body.get("cell_changes", []), list):
        errors.append("cell_changes must be a list")
    layers = body.get("layers") or {}
    proposed, justified = layers.get("proposed"), layers.get("justified")
    if not isinstance(proposed, dict) or not proposed.get("summary"):
        errors.append("layers.proposed.summary is required")
    if not isinstance(justified, dict) or not justified.get("reasoning"):
        errors.append("layers.justified.reasoning is required")
    return errors[:12]


def line_item_errors(lines, cfg: StrategyConfig) -> list[str]:
    if not isinstance(lines, list):
        return ["line_items must be a list"]
    errors = []
    for key in cfg.io_keys:
        mine = [li for li in lines if isinstance(li, dict) and str(li.get("io_key", "")).lower() == key]
        if len(mine) < cfg.lines_per_io:
            errors.append(f"insertion order {key} needs {cfg.lines_per_io} line items, got {len(mine)}")
        for li in mine[:cfg.lines_per_io]:
            empty = [f for f in TEXT_FIELDS if not as_text(li.get(f))]
            if empty:
                errors.append(f"line item of {key} is missing: {', '.join(empty)}")
    return errors[:12]


def body_errors(body: dict, cfg: StrategyConfig) -> list[str]:
    """The whole body: plan part and line items."""
    return (strategy_errors(body, cfg) + line_item_errors(body.get("line_items"), cfg))[:12]


def parse_json(text: str, check) -> tuple[dict | None, list[str]]:
    """Parse a model answer and run `check(body) -> errors` on it."""
    try:
        body = extract_json(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, [f"output is not a JSON object: {exc}"]
    errors = check(body)
    return (body, []) if not errors else (None, errors)


def parse_body(text: str, cfg: StrategyConfig) -> tuple[dict | None, list[str]]:
    return parse_json(text, lambda b: body_errors(b, cfg))


def apply_requested_totals(body: dict, cfg: StrategyConfig) -> str | None:
    """When the planner stated exact channel totals, code rescales each channel row to them (the model's stage mix
    inside the row is kept; an empty row is split evenly). Returns a note, or None when nothing was requested."""
    requested = _lower_keys(body.get("requested_channel_totals"))
    if not isinstance(requested, dict):
        return None
    wanted = {c: _num(requested.get(c)) for c in cfg.channels}
    if any(v is None or v < 0 for v in wanted.values()) or abs(sum(wanted.values()) - 100) > 0.5:
        return None
    matrix = _lower_keys(body["matrix_pct"])
    for c in cfg.channels:
        row = {s: _num(_lower_keys(matrix[c]).get(s)) or 0.0 for s in cfg.stages}
        row_sum = sum(row.values())
        matrix[c] = {s: (row[s] * wanted[c] / row_sum if row_sum > 0 else wanted[c] / len(cfg.stages))
                     for s in cfg.stages}
    body["matrix_pct"] = matrix
    return "channel totals set to the planner's request: " + ", ".join(f"{c} {wanted[c]:g}%" for c in cfg.channels)


def matrix_preview(body: dict, total: float, cfg: StrategyConfig) -> dict:
    """Normalised percent and budget per insertion order key, for the line-item call."""
    pct = matrix_pct(_lower_keys(body["matrix_pct"]), cfg)
    budget = split_amount(total, pct)
    return {k: {"pct": pct[k], "budget": budget[k]} for k in pct}


# ---- money ------------------------------------------------------------------------------------------------
def normalise_pct(raw: dict[str, float]) -> dict[str, float]:
    """Percentages with 2 decimals that add to exactly 100. The rounding difference goes to the largest entry."""
    total = sum(max(v, 0.0) for v in raw.values())
    if total <= 0:
        share = round(100 / len(raw), 2)
        out = {k: share for k in raw}
    else:
        out = {k: round(max(v, 0.0) * 100 / total, 2) for k, v in raw.items()}
    largest = max(out, key=out.get)
    out[largest] = round(out[largest] + 100 - sum(out.values()), 2)
    return out


def split_amount(total: float, pct: dict[str, float]) -> dict[str, float]:
    """Amounts with 2 decimals that add to exactly `total`. The rounding difference goes to the largest share."""
    out = {k: round(total * v / 100, 2) for k, v in pct.items()}
    largest = max(pct, key=pct.get)
    out[largest] = round(out[largest] + total - sum(out.values()), 2)
    return out


def matrix_pct(raw_matrix: dict, cfg: StrategyConfig) -> dict[str, float]:
    """3x3 percentages with 2 decimals: row totals first (they add to 100), then the cells inside each row (they add
    to their row total). A row total the planner stated (25, 40, 35) therefore comes out exactly."""
    raw = {f"{c}_{s}": max(_num(_lower_keys(raw_matrix[c]).get(s)) or 0.0, 0.0) for c in cfg.channels for s in cfg.stages}
    rows = normalise_pct({c: sum(raw[f"{c}_{s}"] for s in cfg.stages) for c in cfg.channels})
    out: dict[str, float] = {}
    for c in cfg.channels:
        cells = {s: raw[f"{c}_{s}"] for s in cfg.stages}
        if rows[c] == 0:
            out.update({f"{c}_{s}": 0.0 for s in cfg.stages})
            continue
        shares = normalise_pct(cells)
        part = {s: round(rows[c] * shares[s] / 100, 2) for s in cfg.stages}
        largest = max(part, key=part.get)
        part[largest] = round(part[largest] + rows[c] - sum(part.values()), 2)
        out.update({f"{c}_{s}": part[s] for s in cfg.stages})
    return out


def _split_pct(raw: dict, cfg: StrategyConfig) -> dict[str, float]:
    raw = _lower_keys(raw) or {}
    return normalise_pct({c: _num(raw.get(c)) or 0.0 for c in cfg.channels})


def _value_like(old, new):
    """Keep the type of the original cell: a number stays a number when the new value parses as one."""
    if isinstance(old, (int, float)) and not isinstance(old, bool):
        n = _num(new)
        if n is not None:
            return int(n) if isinstance(old, int) and n.is_integer() else n
    return new


def check_cell_changes(changes: list, extract, budget_cell: str | None) -> tuple[list[dict], list[str]]:
    kept, warnings = [], []
    names = {s.name.lower(): s.name for s in extract.sheets}
    for change in changes or []:
        if not isinstance(change, dict):
            continue
        sheet = names.get(str(change.get("sheet", "")).strip().lower())
        cell = str(change.get("cell", "")).strip().upper().replace("$", "")
        if "!" in cell:
            cell = cell.split("!")[-1]
        if sheet is None or not re.fullmatch(r"[A-Z]{1,3}\d{1,6}", cell):
            warnings.append(f"cell change dropped: sheet '{change.get('sheet')}' cell '{change.get('cell')}' is not in the brief")
            continue
        old = extract.cell(sheet, cell)
        if old is None:
            warnings.append(f"cell change dropped: {sheet}!{cell} is empty in the brief")
            continue
        new = _value_like(old, change.get("new_value"))
        if new == old or new is None:
            continue
        if isinstance(old, (int, float)) and old > 0 and new == 0:
            warnings.append(f"{sheet}!{cell} is set to 0 (was {old}); check that the line is meant to stop")
        kept.append({"sheet": sheet, "cell": cell, "old_value": old, "new_value": new,
                     "reasoning": as_text(change.get("reasoning")),
                     "touches_total_budget": budget_cell == f"{sheet}!{cell}"})
    return kept, warnings


# ---- assembly ---------------------------------------------------------------------------------------------
def alignment_score(proposal: dict, client: dict, channels) -> float | None:
    """Confidence score, 0 to 100: how close the proposed channel split is to the client brief's split.

    100 minus half the summed absolute gap in percentage points (the share of budget that moved). 100 means the
    same split; 0 means no overlap. None when the client split is empty.
    """
    if sum(float(client.get(c) or 0.0) for c in channels) <= 0:
        return None
    moved = sum(abs(float(proposal.get(c) or 0.0) - float(client.get(c) or 0.0)) for c in channels) / 2
    return round(max(0.0, 100.0 - moved), 1)


def assemble(body: dict, ref: dict, extract, provider: dict, run_id: str, cfg: StrategyConfig,
             ai_initial: dict | None = None, client: dict | None = None,
             ai_initial_reasoning: dict | None = None) -> tuple[dict, list[str]]:
    """Returns (plan document, warnings from assembly). `ref` is the code-made reference saved in run params."""
    total = float(ref["total_budget"])
    ml = ref.get("ml_forecast") or {"status": "not_run", "reason": "run made before the ML step"}
    pct = matrix_pct(_lower_keys(body["matrix_pct"]), cfg)
    budget = split_amount(total, pct)
    row_pct = {c: round(sum(pct[f"{c}_{s}"] for s in cfg.stages), 2) for c in cfg.channels}
    col_pct = {s: round(sum(pct[f"{c}_{s}"] for c in cfg.channels), 2) for s in cfg.stages}
    row_budget = {c: round(sum(budget[f"{c}_{s}"] for s in cfg.stages), 2) for c in cfg.channels}
    col_budget = {s: round(sum(budget[f"{c}_{s}"] for c in cfg.channels), 2) for s in cfg.stages}
    just = _lower_keys(body["matrix_justification"])

    explanations = []
    for c in cfg.channels:
        for s in cfg.stages:
            key = f"{c}_{s}"
            explanations.append({"element": key, "label": f"{c.title()} x {s.title()}", "kind": "cell",
                                 "pct": pct[key], "budget": budget[key], "justification": as_text(just[key])})
    for c in cfg.channels:
        explanations.append({"element": f"total_{c}", "label": f"Total {c.title()}", "kind": "channel_total",
                             "pct": row_pct[c], "budget": row_budget[c],
                             "justification": as_text(just[f"total_{c}"])})
    for s in cfg.stages:
        explanations.append({"element": f"total_{s}", "label": f"Total {s.title()}", "kind": "stage_total",
                             "pct": col_pct[s], "budget": col_budget[s],
                             "justification": as_text(just[f"total_{s}"])})

    ios = []
    for c in cfg.channels:
        for s in cfg.stages:
            key = f"{c}_{s}"
            mine = [li for li in body["line_items"] if str(li.get("io_key", "")).lower() == key][:cfg.lines_per_io]
            shares = normalise_pct({str(i): _num(li.get("share_of_io_pct")) or 0.0 for i, li in enumerate(mine)})
            amounts = split_amount(budget[key], shares) if budget[key] > 0 else {k: 0.0 for k in shares}
            lines = []
            for i, li in enumerate(mine):
                lines.append({"line_item_id": f"LI-{c.upper()}-{s.upper()}-{i + 1}", "io_key": key,
                              "channel": c, "stage": s, "name": str(li["name"]).strip(),
                              "geography": str(li["geography"]).strip(), "device": str(li["device"]).strip(),
                              "creative": str(li["creative"]).strip(), "share_of_io_pct": shares[str(i)],
                              "budget": amounts[str(i)], "kpi": str(li.get("kpi") or "").strip(),
                              "justification": as_text(li["justification"])})
            ios.append({"io_id": f"IO-{c.upper()}-{s.upper()}", "io_key": key, "channel": c, "stage": s,
                        "name": f"{ref['profile'].get('brand') or 'Campaign'} | {c.title()} | {s.title()}",
                        "pct": pct[key], "budget": budget[key], "status": "funded" if budget[key] > 0 else "not funded",
                        "line_items": lines})

    changes, warnings = check_cell_changes(body.get("cell_changes"), extract, ref["profile"]["sources"].get("total_budget"))
    client_in = client or body.get("client_split") or {}
    client = _split_pct(client_in, cfg)
    current = dict(row_pct)
    initial = ai_initial or current
    # The model's reasoning per channel and per stage total, shown on hover next to each proposed number.
    channel_reasoning = {c: as_text(just[f"total_{c}"]) for c in cfg.channels}
    stage_reasoning = {st: as_text(just[f"total_{st}"]) for st in cfg.stages}
    initial_reasoning = ai_initial_reasoning or channel_reasoning
    score = alignment_score(current, client, cfg.channels)
    lead = max(row_pct, key=row_pct.get)
    channel_split = [{"channel": c, "share_pct": row_pct[c], "amount": row_budget[c],
                      "role": "lead" if c == lead else "support"} for c in cfg.channels]
    allocated = round(sum(budget.values()), 2)
    layers_in = body.get("layers") or {}
    proposed = dict(layers_in.get("proposed") or {})
    proposed.setdefault("highlights", [])
    justified = dict(layers_in.get("justified") or {})
    llm_profile = body.get("brief_profile") or {}
    llm_total = _num(llm_profile.get("total_budget"))
    if llm_total is not None and abs(llm_total - total) > TOLERANCE:
        warnings.append(f"the model read the total budget as {llm_total:,.2f}; code uses {total:,.2f} from "
                        f"{ref['profile']['sources'].get('total_budget', 'the brief')}")

    plan = {
        "schema_version": SCHEMA_VERSION,
        "use_case": "strategy",
        "plan_meta": {"plan_id": new_id("pln"), "run_id": run_id, "version": 1, "parent_version": None,
                      "change_request": None, "created_at": now_iso(),
                      "provider": {**provider, "prompt_version": PROMPT_VERSION},
                      "source_upload": ref["source_upload"]},
        "campaign": {k: ref["profile"].get(k) for k in ("brand", "domain", "subdomain", "objective", "market",
                                                         "currency")},
        "budget": {"total": total, "currency": ref["profile"].get("currency"),
                   "source_cell": ref["profile"]["sources"].get("total_budget"), "allocated": allocated,
                   "unallocated": round(total - allocated, 2), "within_budget": allocated <= total + TOLERANCE},
        "split_journey": {"client": {**client, "basis": str(client_in.get("basis") or "")},
                          "ai_initial": initial, "current": current,
                          "ai_initial_reasoning": initial_reasoning, "current_reasoning": channel_reasoning,
                          "stage_reasoning": stage_reasoning, "confidence_score": score},
        "channel_split": channel_split,
        "matrix": {"channels": list(cfg.channels), "stages": list(cfg.stages),
                   "pct": {c: {s: pct[f"{c}_{s}"] for s in cfg.stages} for c in cfg.channels},
                   "budget": {c: {s: budget[f"{c}_{s}"] for s in cfg.stages} for c in cfg.channels},
                   "row_totals_pct": row_pct, "col_totals_pct": col_pct,
                   "row_totals_budget": row_budget, "col_totals_budget": col_budget},
        "matrix_explanations": explanations,
        "insertion_orders": ios,
        "refined_brief": {"file": ref["source_upload"].get("filename"), "sheets": [s["sheet"] for s in ref["sheets"]],
                          "cell_changes": changes},
        "memory": ref["memory"],
        "projections": body.get("projections") or [],
        "timing": plan_section(ml, body.get("timing_recommendation")),
        "layers": {
            "observed": {"brief_file": ref["source_upload"].get("filename"), "sheets": ref["sheets"],
                         "profile": {k: v for k, v in ref["profile"].items() if k != "sources"},
                         "profile_sources": ref["profile"]["sources"],
                         "memory": {"basis": ref["memory"]["basis"], "domains": ref["memory"]["domains"],
                                    "campaign_ids": [m["campaign_id"] for m in ref["memory"]["campaigns"]]},
                         "playbook": ref["playbook"],
                         "ml_timing": ml.get("layers", {}).get("observed") or {"status": ml.get("status"),
                                                                                "reason": ml.get("reason")}},
            "analysed": {"memory_benchmark_pct": (ref["memory"].get("benchmark") or {}),
                         "client_split_pct": client, "ai_initial_split_pct": initial, "current_split_pct": current,
                         "change_vs_client_points": {c: round(current[c] - client[c], 2) for c in cfg.channels},
                         "confidence_score": {"value": score, "basis": "100 minus half the summed absolute gap "
                                              "between the proposed and the client channel split, in points"},
                         "stage_totals_pct": col_pct,
                         "budget_check": f"9 cells add to {sum(pct.values()):.2f}% and {allocated:,.2f} of {total:,.2f}",
                         "cells_changed_in_brief": len(changes),
                         **({"ml_timing": {k: ml["layers"]["analysed"][k] for k in (
                             "kpi_index_planned_start", "kpi_index_best_start", "per_model",
                             "models_agree_on_direction", "ensemble_holdout")}} if ml.get("status") == "ok" else {})},
            "proposed": proposed,
            "justified": {**justified,
                          **({"evidence_summary": body.get("evidence_summary")} if body.get("evidence_summary") else {}),
                          "split_reasoning": {"channels": channel_reasoning, "stages": stage_reasoning},
                          **({"timing": as_text((body.get("timing_recommendation") or {}).get("justification"))}
                             if body.get("timing_recommendation") else {})},
        },
        "validation": {"schema_valid": True, "budget_check": False, "grounding_check": True, "warnings": [],
                       "checked_by": "code"},
    }
    return plan, warnings


def checks(plan: dict, cfg: StrategyConfig) -> tuple[tuple[str, str] | None, list[str]]:
    """Blocking (code, message) or None, and warnings."""
    total = plan["budget"]["total"]
    blocking = None
    warnings: list[str] = []
    cells = [plan["matrix"]["pct"][c][s] for c in cfg.channels for s in cfg.stages]
    if abs(sum(cells) - 100) > 0.01 or plan["budget"]["allocated"] > total + TOLERANCE:
        blocking = ("BUDGET_EXCEEDED", f"matrix adds to {sum(cells):.2f}% and {plan['budget']['allocated']:,.2f} "
                                       f"against a budget of {total:,.2f}")
    for io in plan["insertion_orders"]:
        lines = round(sum(li["budget"] for li in io["line_items"]), 2)
        if abs(lines - io["budget"]) > TOLERANCE:
            blocking = blocking or ("BUDGET_EXCEEDED", f"{io['io_id']}: line items add to {lines:,.2f}, "
                                                       f"the order is {io['budget']:,.2f}")
    for change in plan["refined_brief"]["cell_changes"]:
        if change["touches_total_budget"]:
            blocking = blocking or ("BUDGET_CHANGED", f"the plan changes the brief total budget cell "
                                                      f"{change['sheet']}!{change['cell']}; the client budget is fixed")
    short = [e["element"] for e in plan["matrix_explanations"] if not 3 <= sentences(e["justification"]) <= 6]
    short += [li["line_item_id"] for io in plan["insertion_orders"] for li in io["line_items"]
              if not 3 <= sentences(li["justification"]) <= 6]
    short += [f"{c['sheet']}!{c['cell']}" for c in plan["refined_brief"]["cell_changes"]
              if not 3 <= sentences(c["reasoning"]) <= 6]
    if short:
        warnings.append(f"{len(short)} justification(s) are outside 3 to 6 sentences: {', '.join(short[:6])}")
    return blocking, warnings
