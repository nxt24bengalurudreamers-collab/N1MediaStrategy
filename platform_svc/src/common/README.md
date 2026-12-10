# common (shared libraries)

Code that every service uses. Copied into each container at build time in V1 (decision D-005).

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- `config/` (reads and checks environment variables)
- `llm_adapter/` (one interface; provider chosen by `LLM_PROVIDER`; includes the `mock` provider)
- `trace/` (writes the four-layer records and LLM call log)
- `audit/` (append-only audit events)
- `guardrails/` (budget sum, thresholds, PII, grounding checks)

## What does not go here

- Business logic specific to one use case

## Related

- `doc/architecture/06_config_env_vars.md`
- `doc/architecture/05_ai_agent_and_llm_layer.md`
