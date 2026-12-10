"""LLM input builder and prompt reader for optimization.

The payload carries only aggregated and computed facts: no raw rows, no identifiers beyond line item ids, and no
personal data (the folder passed the PII gate). The model proposes; code computes every number it receives.
The KPI part is the balanced view from the KPI engine (doc/data/optimization_campaign_folder_v1.md section 4).
"""
from __future__ import annotations

from platform_svc.common.settings import PROJECT_ROOT

from ..models.constants import PROMPT_VERSION

PROMPTS_DIR = PROJECT_ROOT / "optimization_svc" / "prompts"
OUTPUT_CONTRACT = ("return one JSON object with keys insertion_orders, actions, projections, layers. "
                   "insertion_orders: the proposed insertion orders for the horizon, each with its line_items (budget, "
                   "status, kpi, frequency cap, dates, basis); a new line uses an id starting PROP- and basis assumption. "
                   "actions: one per diagnosis line (action_id, line_item_id, action_type, quadrant, to_amount, rationale). "
                   "projections, layers.proposed, layers.justified. Code sets from_amount, change_pct and the envelope, "
                   "and checks that the insertion orders and line items add to the horizon total.")


def read_prompt(name: str) -> str:
    """A prompt file from optimization_svc/prompts (optimization_plan.md or optimization_chat.md)."""
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def build_payload(task: str, params: dict, settings) -> dict:
    """The JSON the model receives. `params` is the run's stored params: reference facts, analysis, KPI view."""
    ref = params["reference"]
    analysis = params["analysis"]
    return {
        "task": task,
        "prompt_version": PROMPT_VERSION,
        "campaign": ref["campaign"],
        "budget": {"total": ref["total"], "currency": ref["campaign"]["currency"], "basis": ref["budget_basis"]},
        "window": analysis["window"],
        "campaign_remaining": analysis["campaign_remaining"],
        "counts": analysis["counts"],
        "diagnosis": analysis["diagnosis"],
        "envelopes": analysis["envelopes"],
        "guardrails": analysis["guardrails"],
        "observed": analysis["observed"],
        "analysed": analysis["analysed"],
        "kpi_view": params.get("kpi_view", {}),
        "current_insertion_orders": ref.get("insertion_orders", []),
        "constraints": {"max_step_size_pct": settings.max_step_size_pct, "approval_required": True,
                        "budget_remaining": analysis["campaign_remaining"]},
        "output_contract": OUTPUT_CONTRACT,
    }
