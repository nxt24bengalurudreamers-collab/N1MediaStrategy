"""Observed and analysed layers, and the reference block, built by code (decision D-033).

The model never computes these numbers. Each observed item keeps the sheet and row it came from. Each analysed item
keeps its formula and the ids of its inputs.
"""
from __future__ import annotations

import datetime as dt
import json

from ..models.constants import CHANNELS, STAGES_OK
from .mock_responder import allocate


def _iso(value):
    return value.isoformat() if isinstance(value, (dt.date, dt.datetime)) else value


def _json_safe(value):
    return json.loads(json.dumps(value, default=str))


def _observed_analysed(brief: dict, priors: dict, filename: str) -> tuple[list[dict], list[dict]]:
    """Observed facts with their source cells, and analysed calculations made by code."""
    src = brief["sources"]
    cur = brief["currency"]
    observed = [
        {"id": "O-01", "label": "Total budget", "value": brief["total_budget"], "unit": cur, "source": src["total_budget"]},
        {"id": "O-02", "label": "Currency", "value": cur, "unit": "code", "source": src["total_budget"]},
        {"id": "O-03", "label": "Flight start", "value": _iso(brief["flight_start"]), "unit": "date", "source": src["flight_start"]},
        {"id": "O-04", "label": "Flight end", "value": _iso(brief["flight_end"]), "unit": "date", "source": src["flight_end"]},
        {"id": "O-05", "label": "Flight days", "value": brief["flight_days"], "unit": "days", "source": src["flight_days"]},
        {"id": "O-06", "label": "Objective", "value": brief["objective"], "unit": "text", "source": src["objective"]},
    ]
    n = 7
    io_ids, line_ids, kpi_ids = [], [], []
    for io in brief["ios"]:
        observed.append({"id": f"O-{n:02d}", "label": f"IO budget {io['io_id']} ({io['name']})", "value": io["budget"],
                         "unit": cur, "source": io["source"]})
        io_ids.append(f"O-{n:02d}")
        n += 1
    for li in brief["line_items"]:
        observed.append({"id": f"O-{n:02d}", "label": f"Line budget {li['line_item_id']} ({li['name']})",
                         "value": li["budget"], "unit": cur, "source": li["source"]})
        line_ids.append(f"O-{n:02d}")
        n += 1
        observed.append({"id": f"O-{n:02d}", "label": f"KPI target {li['line_item_id']} ({li['kpi_name']}, "
                                                        f"{li['kpi_direction'].replace('_', ' ')})",
                         "value": li["kpi_target"], "unit": li["kpi_name"], "source": li["source"]})
        kpi_ids.append(f"O-{n:02d}")
        n += 1
    for g in brief["guardrails"]:
        observed.append({"id": f"O-{n:02d}", "label": f"Guardrail {g['metric']}", "value": g["threshold"],
                         "unit": "fraction", "source": g["source"]})
        n += 1

    sum_io = round(sum(io["budget"] for io in brief["ios"]), 2)
    sum_lines = round(sum(li["budget"] for li in brief["line_items"]), 2)
    days_calc = (brief["flight_end"] - brief["flight_start"]).days + 1
    prior = priors["objectives"][brief["objective"]]
    shares = {c: float(prior[c]) for c in CHANNELS}
    amounts = allocate(brief["total_budget"], shares)
    prog_existing = round(sum(li["budget"] for li in brief["line_items"] if li["channel"] == "programmatic"), 2)
    scale = round(amounts.get("programmatic", 0) / prog_existing, 4) if prog_existing else None
    analysed = [
        {"id": "A-01", "label": "Sum of insertion order budgets", "formula": "sum(IO budget)", "value": sum_io,
         "inputs": io_ids},
        {"id": "A-02", "label": "Reconciliation difference, total minus IO sum (must be 0)",
         "formula": "total budget - sum(IO budget)", "value": round(brief["total_budget"] - sum_io, 2),
         "inputs": ["O-01", "A-01"]},
        {"id": "A-03", "label": "Sum of line item budgets", "formula": "sum(line budget)", "value": sum_lines,
         "inputs": line_ids},
        {"id": "A-04", "label": "Flight length, inclusive of both ends", "formula": "(flight end - flight start) + 1",
         "value": days_calc, "inputs": ["O-03", "O-04"]},
        {"id": "A-05", "label": f"Objective prior shares for {brief['objective']} (assumption)",
         "formula": "priors.objectives[objective]",
         "value": " / ".join(f"{c} {shares[c]:g}%" for c in CHANNELS), "inputs": ["O-06"]},
        {"id": "A-06", "label": "Channel amounts from prior shares",
         "formula": "total budget x share / 100",
         "value": " / ".join(f"{c} {amounts[c]:,.2f}" for c in CHANNELS if c in amounts), "inputs": ["O-01", "A-05"]},
        {"id": "A-07", "label": "Programmatic scale factor for the brief's lines",
         "formula": "programmatic amount / sum of brief programmatic line budgets",
         "value": scale, "inputs": ["A-06", "A-03"]},
    ]
    return observed, analysed


def _reference(brief: dict, observed: list[dict], analysed: list[dict], upload: dict, priors: dict,
               settings) -> dict:
    stage = brief["stage"] if brief["stage"] in STAGES_OK else None
    line_items = brief["line_items"]
    largest = max(line_items, key=lambda li: li["budget"])
    kpi = {"primary_kpi": largest["kpi_name"], "direction": largest["kpi_direction"],
           "target": largest["kpi_target"],
           "good_index_threshold": brief["good_index_threshold"] or settings.kpi_good_index}
    guardrails = [{"guardrail_id": f"G-{i + 1:02d}", "metric": g["metric"], "operator": g["operator"],
                   "threshold": g["threshold"], "applies_to": g["applies_to"], "source": "brief",
                   "status": "not_evaluated", "observed_value": None}
                  for i, g in enumerate(brief["guardrails"])]
    return {
        "campaign": {
            "advertiser": brief["advertiser"], "market": brief["market"], "currency": brief["currency"],
            "objective": brief["objective"], "campaign_name": brief["campaign_name"],
            "campaign_id": brief["campaign_id"], "flight_start": _iso(brief["flight_start"]),
            "flight_end": _iso(brief["flight_end"]), "flight_days": brief["flight_days"],
            "as_of_date": _iso(brief["as_of_date"]), "stage": stage,
        },
        "budget_basis": brief["budget_basis"] or "not stated in the brief",
        "kpi": kpi,
        "guardrails": guardrails,
        "layers": {"observed": {"source_files": [upload["filename"]], "items": observed},
                   "analysed": {"calculations": analysed}},
        "source_upload": {"upload_id": upload["upload_id"], "filename": upload["filename"],
                          "sha256": upload["sha256"], "dataset_id": brief["dataset_id"]},
    }


def build_reference(brief: dict, upload: dict, priors: dict, settings) -> dict:
    """Observed, analysed and reference blocks for one brief. Adds '_total', which assembly uses (stored with the run)."""
    observed, analysed = _observed_analysed(brief, priors, upload["filename"])
    ref = _reference(brief, observed, analysed, upload, priors, settings)
    ref["_total"] = brief["total_budget"]
    return ref
