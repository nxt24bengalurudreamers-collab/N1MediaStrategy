"""Optimized strategy file (Excel) written at approval (doc/data/optimization_v1_pipeline.md section 10).

The first four sheets keep the media brief layout (IO Summary, Insertion Orders, Line Items, Guardrails) with the
approved full-flight budgets (spend to date + new remaining), so the file can be the brief of the next optimization
cycle. The other sheets carry the analysis to date, the dimension pivots, the verdict and reasoning with playbook and
memory references, the four layers, warnings and the approval record.
"""
from __future__ import annotations

import json

from platform_svc.services.plan_export import build_workbook


def _brief_sheets(plan: dict, meta: dict) -> list[dict]:
    c, an = plan["campaign"], plan["analysis_to_date"]
    cur = c["currency"]
    asof = an["as_of"]
    summary = [
        ["Document", "Optimized strategy (approved optimization proposal)"],
        ["Dataset ID", c.get("dataset_id") or ""], ["Advertiser", c["advertiser"]], ["Vertical", c.get("vertical") or ""],
        ["Market", c["market"]], ["Currency", cur], ["Campaign", c["campaign_name"]],
        ["Campaign ID", c.get("campaign_id") or ""], ["Objective", c["objective"].title()],
        ["Flight start", c["flight_start"]], ["Flight end", c["flight_end"]], ["Flight days", c["flight_days"]],
        [f"Total budget ({cur})", plan["budget"]["total"]],
        ["Spend to date at optimization", plan["budget"]["spent_to_date"]],
        ["Remaining budget re-allocated", plan["budget"]["remaining"]],
        ["Data available to", asof["data_end"]], ["Flight days elapsed at optimization", asof["days_elapsed"]],
        ["Optimization verdict", plan["verdict"]["label"]],
        ["Plan version", plan["plan_meta"]["version"]], ["Approval id", meta["approval_id"]],
    ]
    ios = [[io["io_id"], io["name"], io["new_total_budget"], "Even", io["original_budget"], io["spend_to_date"],
            io["baseline_remaining"], io["new_remaining"], io["change_pct"], io["stage"]]
           for io in plan["proposal"]["insertion_orders"]]
    lines = []
    for io in plan["proposal"]["insertion_orders"]:
        for li in io["line_items"]:
            k = li["kpi"]
            lines.append([li["line_item_id"], li["name"], io["io_id"], li["type"], li["new_total_budget"], k["name"],
                          k["target"], "higher is better" if k["direction"] == "higher_is_better" else "lower is better",
                          next((l.get("frequency_cap_per_week") for l in an["line_items"]
                                if l["line_item_id"] == li["line_item_id"]), None),
                          li["original_budget"], li["spend_to_date"], li["baseline_remaining"], li["new_remaining"],
                          li["change_pct"], "; ".join(li["settings_changes"]), li["reason"]])
    guards = [[g["metric"], g["threshold"], g["applies_to"], g["status"], ", ".join(g.get("failing_line_items") or [])]
              for g in plan["guardrails"]]
    return [
        {"name": "IO Summary", "title": "IO summary (optimized)", "blocks": [{"headers": ["Field", "Value"], "rows": summary}]},
        {"name": "Insertion Orders", "title": "Insertion orders: approved full-flight budgets",
         "blocks": [{"headers": ["IO ID", "Insertion Order", f"Budget ({cur})", "Pacing", "Original budget",
                                 "Spend to date", "Baseline remaining", "New remaining", "Change % (remaining)",
                                 "Funnel stage"], "rows": ios}]},
        {"name": "Line Items", "title": "Line items: approved full-flight budgets and settings changes",
         "blocks": [{"headers": ["Line Item ID", "Line Item", "IO ID", "Type", f"Budget ({cur})", "KPI", "KPI target",
                                 "KPI direction", "Frequency cap (per week)", "Original budget", "Spend to date",
                                 "Baseline remaining", "New remaining", "Change % (remaining)", "Settings changes",
                                 "Reason"], "rows": lines}]},
        {"name": "Guardrails", "title": "Guardrails",
         "blocks": [{"headers": ["Guardrail", "Threshold", "Applies to", "Status at optimization", "Failing line items"],
                     "rows": guards or [["none", "", "", "", ""]]}]},
    ]


def _analysis_sheet(plan: dict) -> dict:
    an = plan["analysis_to_date"]
    c = an["campaign"]
    camp_rows = [[k.replace("_", " "), v] for k, v in c.items() if not isinstance(v, (list, dict))]
    io_rows = [[io["io_id"], io["name"], io["stage"], io["budget"], io["spend_to_date"], io["expected_spend_to_date"],
                io["pacing_pct"], io["pace_status"], io["remaining_budget"]] for io in an["insertion_orders"]]
    st_rows = [[s["stage"], s["share_of_budget_pct"], s["share_of_spend_pct"], s["budget"], s["spend_to_date"],
                s["pacing_pct"], s["pace_status"]] for s in an["stages"]]
    li_rows = [[l["line_item_id"], l["name"], l["type"], l["budget"], l["spend_to_date"], l["pacing_pct"],
                l["pace_status"], l["kpi"]["name"], l["kpi"]["target"], l["kpi"]["actual_to_date"],
                l["kpi"]["index_to_date"], l["kpi"]["actual_trailing"], l["kpi"]["index_trailing"], l["kpi"]["status"],
                (l["viewability_guardrail"] or {}).get("observed")] for l in an["line_items"]]
    s = plan["analysis_summary"]
    return {"name": "Analysis To Date", "title": f"Analysis to date: day {an['as_of']['days_elapsed']} of "
                                                 f"{an['as_of']['flight_days']} (observed and computed by code)",
            "blocks": [
                {"heading": "Narrative (model, from code numbers)", "headers": ["#", "Line"],
                 "rows": [[n + 1, t] for n, t in enumerate(s["summary_lines"])]},
                {"heading": "Campaign", "headers": ["Measure", "Value"], "rows": camp_rows},
                {"heading": "Insertion orders", "headers": ["IO ID", "Name", "Stage", "Budget", "Spend", "Expected",
                                                           "Pacing %", "Status", "Remaining"], "rows": io_rows},
                {"heading": "Funnel stages", "headers": ["Stage", "Share of budget %", "Share of spend %", "Budget",
                                                        "Spend", "Pacing %", "Status"], "rows": st_rows},
                {"heading": "Line items", "headers": ["Line item ID", "Name", "Type", "Budget", "Spend", "Pacing %",
                                                     "Status", "KPI", "Target", "Actual to date", "Index to date",
                                                     "Actual trailing", "Index trailing", "KPI status", "Viewability"],
                 "rows": li_rows},
                {"heading": "Working well", "headers": ["Item", "Evidence"],
                 "rows": [[w.get("item"), w.get("evidence")] for w in s["working_well"]] or [["none", ""]]},
                {"heading": "Not working", "headers": ["Item", "Evidence"],
                 "rows": [[w.get("item"), w.get("evidence")] for w in s["not_working"]] or [["none", ""]]},
            ]}


def _pivot_sheet(plan: dict) -> dict:
    blocks = []
    for dim, p in plan["dimension_pivots"].items():
        kpis = [k for k in ("spend", "impressions", "clicks", "conversions", "ctr", "cpm", "viewability", "vcr",
                            "cpcv", "vcpm", "cpa") if k in p["kpis"]]
        rows = [[r["value"], r.get("share_of_spend")] + [r.get(k) for k in kpis]
                + [", ".join(f"{a}={b}" for a, b in r.get("index_vs_total", {}).items())] for r in p["rows"]]
        rows.append(["TOTAL", 1.0] + [p["total"].get(k) for k in kpis] + [""])
        blocks.append({"heading": f"{dim.title()} ({p['file_name']}; grouped by {', '.join(p['group_by'])})",
                       "headers": [dim.title(), "Share of spend"] + kpis + ["Index vs total"], "rows": rows})
    blocks.append({"heading": "Proposed dimension actions", "headers": ["Dimension", "Value", "Change", "Evidence"],
                   "rows": [[d["dimension"], d["value"], d["change"], d["evidence"]]
                            for d in plan["proposal"]["dimension_actions"]] or [["none", "", "", ""]]})
    return {"name": "Dimension KPIs", "title": "Pivot KPIs per dimension (no cross-dimension merge)", "blocks": blocks}


def _reasoning_sheet(plan: dict) -> dict:
    r, v = plan["reasoning"], plan["verdict"]
    mem = plan["memory_used"]["rows"]
    return {"name": "Verdict & Reasoning", "title": "Verdict and reasoning (model), with playbook and memory",
            "blocks": [
                {"headers": ["Field", "Value"], "rows": [["Verdict", v["label"]], ["Headline", v["headline"]],
                                                         ["Code signal", v["code_signal"]],
                                                         ["Agrees with code", "yes" if v["agrees_with_code"] else "no"],
                                                         ["Confidence", r["confidence"]]]},
                {"heading": "Reasoning", "headers": ["#", "Line"], "rows": [[n + 1, t] for n, t in enumerate(r["lines"])]},
                {"heading": "Playbook references", "headers": ["Reference"], "rows": [[x] for x in r["playbook_refs"]] or [["none"]]},
                {"heading": "Assumptions, risks, what would change", "headers": ["Kind", "Text"],
                 "rows": [["Assumption", x] for x in r["assumptions"]] + [["Risk", x] for x in r["risks"]]
                         + [["Would change the answer", x] for x in r["what_would_change"]] or [["none", ""]]},
                {"heading": f"Historical memory used ({plan['memory_used']['basis']})",
                 "headers": ["Memory id", "Cited", "Brand", "Domain", "Subdomain", "Checkpoint", "Verdict", "Situation",
                             "Action taken", "Reasoning", "Outcome"],
                 "rows": [[m["memory_id"], "yes" if m["memory_id"] in r["memory_refs"] else "no", m["brand_name"],
                           m["domain"], m["subdomain"], m["checkpoint_label"], m["verdict_level"], m["situation"],
                           m["action_taken"], m["reasoning"], m.get("outcome")] for m in mem] or [["none"] + [""] * 10]},
                {"heading": "Planner inputs in the review chat", "headers": ["#", "Message"],
                 "rows": [[n + 1, t] for n, t in enumerate(plan.get("planner_inputs") or [])] or [["-", "none"]]},
                {"heading": "Projections (assumption-based, not observed)", "headers": ["Metric", "Value", "Basis"],
                 "rows": [[p.get("metric"), str(p.get("value")), p.get("basis")] for p in plan["projections"]] or [["none", "", ""]]},
            ]}


def _layers_sheet(plan: dict) -> dict:
    blocks = []
    for n, layer in enumerate(("observed", "analysed", "proposed", "justified"), start=1):
        payload = plan["layers"][layer]
        rows = [[k, json.dumps(v, default=str, ensure_ascii=False)[:32000] if not isinstance(v, str) else v]
                for k, v in payload.items()]
        blocks.append({"heading": f"{n}. {layer.title()}", "headers": ["Key", "Value"], "rows": rows})
    return {"name": "Four Layers", "title": "Four layers: observed, analysed, proposed, justified", "blocks": blocks}


def build_optimization_xlsx(plan: dict, meta: dict) -> bytes:
    sheets = _brief_sheets(plan, meta) + [
        _analysis_sheet(plan), _pivot_sheet(plan), _reasoning_sheet(plan), _layers_sheet(plan),
        {"name": "Sources & Warnings", "title": "Source files and validation warnings",
         "blocks": [{"heading": "Source files", "headers": ["File", "Role", "Rows", "sha256", "Dataframe id"],
                     "rows": [[f["file"], f["role"], f.get("rows"), f["sha256"], f.get("dataframe_id")]
                              for f in plan["layers"]["observed"]["source_files"]]},
                    {"heading": "Warnings", "headers": ["Warning"],
                     "rows": [[w] for w in plan["validation"]["warnings"]] or [["none"]]}]},
    ]
    return build_workbook(sheets, {
        "Run id": meta["run_id"], "Trace id": meta["trace_id"], "Use case": meta["use_case_id"],
        "Plan version": plan["plan_meta"]["version"], "Plan sha256": meta["plan_sha256"],
        "Approval id": meta["approval_id"], "Approved by": meta["approved_by"], "Approved at": meta["approved_at"],
        "Provider": f"{plan['plan_meta']['provider']['name']} ({plan['plan_meta']['provider']['model']})",
        "Note": "Human approval recorded. Changes are applied by people in DV360; the engine never writes to it.",
    })
