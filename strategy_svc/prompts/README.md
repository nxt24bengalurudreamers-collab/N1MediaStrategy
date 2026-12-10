# prompts (strategy)

The two prompts the strategy pipeline sends to the LLM. The pipeline reads them by file name from this folder (`strategy_svc/services/payload.py`).

## What is here

- `strategy_plan.md`: the plan prompt (`strategy.v1`). The model returns the plan body only: channel split, insertion orders, projections, and the proposed and justified layers. Code adds the rest.
- `strategy_chat.md`: the chat prompt (`strategy.v1`). The model answers a question, or returns a regenerated plan body for a change request.

Both prompts state the output contract. The plan is checked against `platform_svc/schemas/plan_schema_v1.json` in code.

## Rules

- A change to a prompt changes the output, so bump the prompt version (`PROMPT_VERSION` in `strategy_svc/src/strategy_svc/models/constants.py`) and note it in the decision log.
- Prompts hold no client data and no personal data.
