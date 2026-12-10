# api

HTTP routes for `/api/platform/v1/*`. Thin: validate the request, call a service, return the response or the error envelope.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- One router file per resource (projects, dataset_versions, approvals, pushbacks, feedback, traces, audit_events, guardrail_policies, test_scenarios)

## What does not go here

- Business rules (put them in `services/`)
- Direct database queries

## Related

- `doc/api/09_api_contract.md` section 2
