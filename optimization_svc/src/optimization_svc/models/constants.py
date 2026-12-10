"""Constants for optimization v1: service name and the stage list (doc/flowDetails/optimization_v1_flow.md).

No I/O here. Thresholds come from environment variables (platform settings and optimization_svc config.py).
"""
from __future__ import annotations

SERVICE = "optimization"

# Stage names shown in the UI, in run order.
STAGE_NAMES = [
    ("uploading", "Selecting campaign folder"),
    ("extracting_data", "Reading brief, SDF and dimension files"),
    ("building_pivots", "Building pivot tables (creative, device, geography)"),
    ("analysing", "Analysing pacing and KPIs to date"),
    ("loading_context", "Loading playbook and historical memory"),
    ("calling_llm", "Calling LLM"),
    ("parsing_llm_output", "Parsing LLM output"),
    ("validating", "Validating proposal"),
    ("saved", "Saved"),
]

__all__ = ["SERVICE", "STAGE_NAMES"]
