# services

Business logic for the platform: dataset upload and validation, PII scan, approval matrix and separation of duties, pushback re-run requests, feedback, trace and audit writing.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- One module per concern, with unit tests next to the code

## What does not go here

- HTTP handling
- Direct LLM calls (use `common/llm_adapter`)

## Related

- `doc/governance/13_hitl_pushback_approval.md`
- `doc/governance/12_compliance_privacy_security.md` (PII)
