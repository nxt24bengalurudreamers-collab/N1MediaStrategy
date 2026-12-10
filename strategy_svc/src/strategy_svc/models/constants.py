"""Constants for the strategy use case. Pure values: no I/O and no imports from the rest of the service."""

SERVICE = "strategy"
PROMPT_VERSION = "strategy.v2"
SCHEMA_VERSION = "strategy_plan.v2"
STAGE_NAMES = [
    ("uploading", "Uploading"),
    ("extracting_text", "Extracting text"),
    ("loading_context", "Loading playbook and memory"),
    ("calling_llm", "Calling LLM"),
    ("parsing_llm_output", "Parsing LLM output"),
    ("validating", "Validating plan"),
    ("saved", "Saved"),
]
TOLERANCE = 0.5
