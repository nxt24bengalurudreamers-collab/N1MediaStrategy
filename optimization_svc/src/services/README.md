# services

Run orchestration and the optimization strategy composer: insights and KPIs go to the LLM; the output is validated (grounding, step size, tracking-first) before it is stored.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- Orchestrator (queued to succeeded or needs_review)
- Composer that builds the optimization strategy JSON with observed and projected parts kept separate

## What does not go here

- Writing to ad platforms (not allowed in V1; `FEATURE_WRITEBACK=false`)

## Related

- `doc/flowDetails/optimization_run_flow.md`
- `doc/architecture/05_ai_agent_and_llm_layer.md` section 2
