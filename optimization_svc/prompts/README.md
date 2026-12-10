# prompts (optimization)

`optimization_plan.md`: the prompt for the plan body (actions, projections, proposed and justified layers).

`optimization_chat.md`: the prompt for a chat answer, which regenerates the plan only when a change is requested.

Both are read by `services/payload.py` (`read_prompt`). The payload carries `prompt_version` `optimization.v1` and aggregated facts only (see `services/payload.py`).
