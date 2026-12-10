# services

UC-1 business logic: brief extraction (IO parsed in code, text via LLM), availability check, costing formulas, mix proposal, grounding and budget checks.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- One module per step of the Flow 1 diagram
- Costing formulas as code, with unit tests

## What does not go here

- Calls to the LLM outside `common/llm_adapter`
- Arithmetic delegated to the model

## Related

- `doc/architecture/05_ai_agent_and_llm_layer.md` section 2
- `doc/flowDetails/strategy_run_flow.md`
