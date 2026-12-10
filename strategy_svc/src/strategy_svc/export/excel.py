"""Final strategy plan as Excel (decision D-038). Sheets follow 12 section 7.4.

The workbook is built by platform_svc.plan_export.build_workbook. This module only chooses the sheets and rows.
"""
from __future__ import annotations

from platform_svc.services.plan_export import build_workbook


def _layers_sheet(plan: dict) -> dict:
    observed_rows = [[i["id"], i["label"], i["value"], i["unit"], i["source"]]
                     for i in plan["layers"]["observed"]["items"]]
    analysed_rows = [[c["id"], c["label"], c["formula"], c["value"], ", ".join(c["inputs"])]
                     for c in plan["layers"]["analysed"]["calculations"]]
    justified = plan["layers"]["justified"]
    return {"name": "Four layers", "title": "Four layers: observed, analysed, proposed, justified", "blocks": [
        {"heading": "1. Observed (from the brief, with source cells)",
         "headers": ["Id", "Label", "Value", "Unit", "Source"], "rows": observed_rows},
        {"heading": "2. Analysed (calculations made by code)",
         "headers": ["Id", "Label", "Formula", "Value", "Inputs"], "rows": analysed_rows},
        {"heading": "3. Proposed",
         "headers": ["Item", "Text"],
         "rows": [["Summary", plan["layers"]["proposed"]["summary"]]]
                 + [[f"Highlight {n + 1}", h] for n, h in enumerate(plan["layers"]["proposed"]["highlights"])]},
        {"heading": "4. Justified (why)",
         "headers": ["Item", "Text"],
         "rows": [["Reasoning", r] for r in justified["reasoning"]]
                 + [[f"Assumption {a['assumption_id']} ({a['confidence']})", a["statement"]]
                    for a in justified["assumptions"]]
                 + [["Confidence", justified["confidence"]]]
                 + [["Risk", r] for r in justified["risks"]]
                 + [["Would change the answer", r] for r in justified["what_would_change_the_answer"]]},
    ]}


def build_strategy_xlsx(plan: dict, meta: dict) -> bytes:
    campaign, budget = plan["campaign"], plan["budget"]
    summary_rows = [
        ["Advertiser", campaign["advertiser"]], ["Market", campaign["market"]],
        ["Objective", campaign["objective"]], ["Campaign", campaign["campaign_name"]],
        ["Flight", f"{campaign['flight_start']} to {campaign['flight_end']} ({campaign['flight_days']} days)"],
        ["Budget total", budget["total"]], ["Currency", budget["currency"]], ["Budget basis", budget["basis"]],
        ["Allocated", budget["allocated"]], ["Unallocated", budget["unallocated"]],
        ["Plan version", plan["plan_meta"]["version"]],
        ["Provider", f"{plan['plan_meta']['provider']['name']} ({plan['plan_meta']['provider']['model']})"],
        ["Fallback used", "yes" if plan["plan_meta"]["provider"]["fallback"] else "no"],
        ["Source file", plan["plan_meta"]["source_upload"]["filename"]],
        ["Source sha256", plan["plan_meta"]["source_upload"]["sha256"]],
        ["Projections", "Assumption-based. Not observed performance (see Projections sheet)."],
    ]
    sheets = [
        {"name": "Summary", "title": "Media strategy plan (proposal, approved by a human)",
         "blocks": [{"headers": ["Field", "Value"], "rows": summary_rows},
                    {"heading": "Highlights",
                     "headers": ["#", "Highlight"],
                     "rows": [[n + 1, h] for n, h in enumerate(plan["layers"]["proposed"]["highlights"])]}]},
        {"name": "Channel split", "title": "Channel split",
         "blocks": [{"headers": ["Channel", "Share %", "Amount", "Role", "Rationale"],
                     "rows": [[c["channel"], c["share_pct"], c["amount"], c["role"], c["rationale"]]
                              for c in plan["channel_split"]]}]},
        {"name": "Insertion orders", "title": "Insertion orders",
         "blocks": [{"headers": ["IO ID", "Insertion order", "Budget", "Pacing", "Status"],
                     "rows": [[io["io_id"], io["name"], io["budget"], io["pacing"], io["status"]]
                              for io in plan["insertion_orders"]]}]},
        {"name": "Line items", "title": "Line items (existing, resized or proposed)",
         "blocks": [{"headers": ["IO ID", "Line item ID", "Name", "Channel", "Platform", "Type", "Budget", "Status",
                                 "KPI", "KPI target", "Direction", "Frequency cap/week", "Start", "End", "Basis"],
                     "rows": [[io["io_id"], li["line_item_id"], li["name"], li["channel"], li["platform"], li["type"],
                               li["budget"], li["status"], li["kpi"]["name"], li["kpi"]["target"],
                               li["kpi"]["direction"], li["frequency_cap_per_week"], li["start_date"],
                               li["end_date"], li["basis"]]
                              for io in plan["insertion_orders"] for li in io["line_items"]]}]},
        {"name": "Guardrails", "title": "Guardrails (from the brief)",
         "blocks": [{"headers": ["Id", "Metric", "Operator", "Threshold", "Applies to", "Status"],
                     "rows": [[g["guardrail_id"], g["metric"], g["operator"], g["threshold"], g["applies_to"],
                               g["status"]] for g in plan["guardrails"]]}]},
        {"name": "Projections", "title": "Projections: assumption-based, not observed",
         "blocks": [{"headers": ["Id", "Metric", "Low", "High", "Unit", "Basis", "Assumptions"],
                     "rows": [[p["projection_id"], p["metric"], p["low"], p["high"], p["unit"], p["basis"],
                               ", ".join(p["assumption_ids"])] for p in plan["projections"]]}]},
        _layers_sheet(plan),
        {"name": "Warnings", "title": "Validation warnings (code checks)",
         "blocks": [{"headers": ["Warning"], "rows": [[w] for w in plan["validation"]["warnings"]] or [["none"]]}]},
    ]
    return build_workbook(sheets, {
        "Run id": meta["run_id"], "Trace id": meta["trace_id"], "Use case": meta["use_case_id"],
        "Plan version": plan["plan_meta"]["version"], "Plan sha256": meta["plan_sha256"],
        "Approval id": meta["approval_id"], "Approved by": meta["approved_by"],
        "Approved at": meta["approved_at"],
        "Note": "Human approval recorded. The engine does not write to any ad platform.",
    })
