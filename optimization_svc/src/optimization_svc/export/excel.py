"""Final optimization plan as Excel (decision D-038). The first two sheets are the insertion orders and line items
of the approved proposal (doc/data/optimization_campaign_folder_v1.md section 5)."""
from __future__ import annotations

from platform_svc.services.plan_export import build_workbook


def _insertion_order_sheets(plan: dict) -> list[dict]:
    orders = plan.get("insertion_orders") or []
    io_rows = [[io["io_id"], io["name"], io["budget"], io["pacing"], io["status"]] for io in orders]
    line_headers = ["IO ID", "Line item ID", "Line item", "Channel", "Platform", "Type", "Budget (horizon)", "Status",
                    "KPI", "KPI target", "KPI direction", "Frequency cap per week", "Start", "End", "Basis"]
    line_rows = [[io["io_id"], li["line_item_id"], li["name"], li["channel"], li["platform"], li["type"], li["budget"],
                  li["status"], li["kpi"]["name"], li["kpi"]["target"], li["kpi"]["direction"],
                  li["frequency_cap_per_week"], li["start_date"], li["end_date"], li["basis"]]
                 for io in orders for li in io["line_items"]]
    return [
        {"name": "Insertion orders", "title": "Insertion orders (proposed for the next window)",
         "blocks": [{"headers": ["IO ID", "Insertion order", "IO budget", "Pacing", "Status"],
                     "rows": io_rows or [["none", "", "", "", ""]]}]},
        {"name": "Line items", "title": "Line items (proposed for the next window)",
         "blocks": [{"headers": line_headers, "rows": line_rows or [["none"] + [""] * (len(line_headers) - 1)]}]},
    ]


def _layers_sheet(plan: dict) -> dict:
    observed_rows = [[i["id"], i["label"], i["value"], i["unit"], i["source"]]
                     for i in plan["layers"]["observed"]["items"]]
    analysed_rows = [[c["id"], c["label"], c["formula"], c["value"], ", ".join(c["inputs"])]
                     for c in plan["layers"]["analysed"]["calculations"]]
    justified = plan["layers"]["justified"]
    return {"name": "Four layers", "title": "Four layers: observed, analysed, proposed, justified", "blocks": [
        {"heading": "1. Observed (from the campaign folder files and the brief)",
         "headers": ["Id", "Label", "Value", "Unit", "Source"], "rows": observed_rows},
        {"heading": "2. Analysed (calculations made by code, including the KPI totals)",
         "headers": ["Id", "Label", "Formula", "Value", "Inputs (KPI row ids)"], "rows": analysed_rows},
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


def build_optimization_xlsx(plan: dict, meta: dict) -> bytes:
    campaign, budget, window = plan["campaign"], plan["budget"], plan["optimization_window"]
    counts: dict[str, int] = {}
    for d in plan["diagnosis"]:
        counts[d["quadrant"]] = counts.get(d["quadrant"], 0) + 1
    summary_rows = [
        ["Advertiser", campaign["advertiser"]], ["Market", campaign["market"]],
        ["Campaign", campaign["campaign_name"]], ["Objective", campaign["objective"]],
        ["Analysis window", f"{window['analysis_start']} to {window['analysis_end']} ({window['analysis_days']} days)"],
        ["Horizon (proposed)", f"{window['horizon_start']} to {window['horizon_end']} ({window['horizon_days']} days)"],
        ["Campaign budget total", budget["total"]], ["Currency", budget["currency"]],
        ["Horizon allocated (insertion orders and line items)", budget["allocated"]],
        ["Unallocated of the remaining budget", budget["unallocated"]],
        ["Quadrant counts", ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))],
        ["Plan version", plan["plan_meta"]["version"]],
        ["Provider", f"{plan['plan_meta']['provider']['name']} ({plan['plan_meta']['provider']['model']})"],
        ["Fallback used", "yes" if plan["plan_meta"]["provider"]["fallback"] else "no"],
        ["Campaign folder", plan["plan_meta"]["source_upload"]["filename"]],
        ["Manifest sha256", plan["plan_meta"]["source_upload"]["sha256"]],
        ["Projections", "Assumption-based. Not observed performance (see Projections sheet)."],
    ]
    sheets = _insertion_order_sheets(plan) + [
        {"name": "Summary", "title": "Optimization plan (proposal, approved by a human)",
         "blocks": [{"headers": ["Field", "Value"], "rows": summary_rows},
                    {"heading": "Highlights", "headers": ["#", "Highlight"],
                     "rows": [[n + 1, h] for n, h in enumerate(plan["layers"]["proposed"]["highlights"])]}]},
        {"name": "Diagnosis", "title": "Diagnosis per line item (code)",
         "blocks": [{"headers": ["Line item ID", "Name", "Pacing %", "Pace status", "KPI index", "KPI status",
                                 "Quadrant", "Spend (window)", "Conversions (window)", "Tracking break"],
                     "rows": [[d["line_item_id"], d["name"], d["pacing_pct"], d["pace_status"], d["kpi_index"],
                               d["kpi_status"], d["quadrant"], d["spend"], d["conversions"],
                               "yes" if d["tracking_break"] else "no"] for d in plan["diagnosis"]]}]},
        {"name": "Actions", "title": "Proposed actions (each needs approval)",
         "blocks": [{"headers": ["Action", "Line item ID", "Type", "Quadrant", "From", "To", "Change %", "Rationale"],
                     "rows": [[a["action_id"], a["line_item_id"], a["action_type"], a["quadrant"], a["from_amount"],
                               a["to_amount"], a["change_pct"], a["rationale"]] for a in plan["actions"]]}]},
        {"name": "Guardrails", "title": "Guardrails",
         "blocks": [{"headers": ["Id", "Metric", "Operator", "Threshold", "Applies to", "Status", "Observed"],
                     "rows": [[g["guardrail_id"], g["metric"], g["operator"], g["threshold"], g["applies_to"],
                               g["status"], g["observed_value"]] for g in plan["guardrails"]]}]},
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
        "Note": "Human approval recorded. Changes are applied by people in the ad platform; the engine does not write to it.",
    })
