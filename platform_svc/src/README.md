# platform_svc/src

Source code of the shared services: projects, dataset uploads, PII scan, guardrail policies, approvals, pushbacks, feedback, traces, audit, LLM call log.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- `api/`, `services/`, `models/`, `schemas/`, `common/` subfolders
- Application entry point and start-up checks (refuses `stub` auth and `mock` LLM in prod)

## What does not go here

- Analytics logic for pacing or quadrants (that is `optimization_svc`)
- Strategy logic (that is `strategy_svc`)

## Related

- `doc/data/07_data_model_erd.md`
- `doc/api/09_api_contract.md`
