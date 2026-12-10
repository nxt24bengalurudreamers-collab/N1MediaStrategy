# platform_svc — Shared services

Owns schema `platform`: projects, dataset uploads and versions, PII scan, guardrail policies, approvals, pushbacks, feedback, reasoning traces, LLM call log, audit events, test scenarios. Exposes `/api/platform/v1/*` (see `doc/api/09_api_contract.md`).

Design: `doc/architecture/04_system_architecture.md`, `doc/data/07_data_model_erd.md`.

Source material for the challenge (PDF, playbook, dataset pack, template, photos) is kept in this folder's `doc/` subfolder. Register: `doc/inputs/README.md`.

Status: **Planned.** No code yet (Phase 2 starts after Gate A).
