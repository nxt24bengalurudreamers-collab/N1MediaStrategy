"""Constants for the optimization use case: service name, prompt version, stage list, states and check tolerance.

No I/O here. Numeric thresholds (pacing band, step size, KPI good index, tracking-break click minimum) are not in this
file: they come from environment variables through platform_svc.settings. The KPI catalogue is config
(optimization_svc/config/kpi_catalogue.json).
"""
from __future__ import annotations

SERVICE = "optimization"
PROMPT_VERSION = "optimization.v2"

# Stage names shown in the UI, in run order (doc/flowDetails/optimization_run_flow.md).
STAGE_NAMES = [
    ("uploading", "Uploading"),
    ("extracting_data", "Extracting data"),
    ("building_pivots", "Building pivot tables"),
    ("analysing", "Analysing performance"),
    ("building_kpis", "Building KPI table"),
    ("calling_llm", "Calling LLM"),
    ("parsing_llm_output", "Parsing LLM output"),
    ("validating", "Validating plan"),
    ("saved", "Saved"),
]

# Quadrants as classified by code. not_classified covers missing data, a missing KPI and a tracking break.
QUADRANTS = ("Q1", "Q2", "Q3", "Q4", "not_classified")
PACE_STATES = ("on_track", "under", "over", "not_evaluated")
KPI_STATES = ("good", "low", "not_evaluated")

# Campaign stages accepted from the brief (anything else is stored as null).
STAGES_OK = ("planning", "launch", "early", "mid", "late", "ended")

# Money tolerance (currency units) for budget checks, the same rounding allowance as the brief reconciliation.
TOLERANCE = 0.5

# Percentage points allowed above the step limit before a budget change fails the step-size check (rounding only).
STEP_ROUNDING_PCT = 0.01

# Line types left out of the viewability guardrail (connected TV is measured differently).
CTV_LINE_TYPES = ("connected tv",)

# Most recent days of the day pivot that are shown to the model in the LLM payload.
PIVOT_SUMMARY_DAYS = 15

__all__ = ["SERVICE", "PROMPT_VERSION", "STAGE_NAMES", "QUADRANTS", "PACE_STATES", "KPI_STATES", "STAGES_OK",
           "TOLERANCE", "STEP_ROUNDING_PCT", "CTV_LINE_TYPES", "PIVOT_SUMMARY_DAYS"]
