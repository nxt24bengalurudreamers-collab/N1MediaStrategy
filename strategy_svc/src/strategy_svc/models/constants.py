"""Constants for the strategy use case (V1). Pure values: no I/O and no imports from the rest of the service."""

SERVICE = "strategy"
PROMPT_VERSION = "strategy.v1"
STAGE_NAMES = [
    ("uploading", "Uploading"),
    ("extracting_text", "Extracting text"),
    ("calling_llm", "Calling LLM"),
    ("parsing_llm_output", "Parsing LLM output"),
    ("validating", "Validating plan"),
    ("saved", "Saved"),
]
CHANNELS = ("social", "programmatic", "search")
STAGES_OK = ("planning", "launch", "early", "mid", "late", "ended")
TOLERANCE = 0.5
