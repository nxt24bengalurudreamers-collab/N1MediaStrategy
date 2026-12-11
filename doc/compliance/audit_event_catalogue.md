# Audit event catalogue

Status: Draft (added 2026-12-11)
Checklist items covered: AUD-01 to AUD-13 (catalogue for AUD-04, AUD-05; status notes for the rest)
Owner role: Engineering lead (catalogue); internal audit / governance officer (status decision)

Source: code search for `audit_event(` and `ctx.audit(` in `*/src` on 2026-12-11. "Seen in DB" comes from the read-only check of `localOnly/control.db` (40 rows; `doc/compliance/2026-12-11_evidence_db_and_code_checks.md` check 9).

## 1. Writer and record shape

- Writer: `platform_svc/src/platform_svc/services/audit.py:12-20`. Insert only; the module never updates or deletes. It also writes one JSON log line `audit`.
- Run-level wrapper: `RunContext.audit` (`platform_svc/src/platform_svc/services/plan_runs.py:216-217`) fills environment, actor and request id from the run context.
- Table `audit_events` (`platform_svc/migrations/0001_v1.sql:157-167`): `event_id`, `environment_id`, `actor_user_id`, `action`, `entity_type`, `entity_id`, `request_id`, `detail_json`, `created_at` (ISO-8601 UTC, microseconds; `platform_svc/src/platform_svc/common/helpers.py:23-25`).
- Read: `GET /api/platform/v1/admin/governance` (admin only, active environment only, newest 500 max; `platform_svc/src/platform_svc/api/routes_platform.py:219-237`).

## 2. Every action emitted in code

| Action | Emitted at | entity_type / entity_id | detail_json keys | Seen in DB |
|---|---|---|---|---|
| `login` | `platform_svc/src/platform_svc/services/auth.py:124` | user / user_id | none | 10 |
| `login_failed` | `auth.py:116` | user / **typed username** | none; environment and actor null | 2 |
| `logout` | `auth.py:152` | user / user_id | none | 2 |
| `environment_switched` | `auth.py:165` | environment / target id | `from` | 0 |
| `user_created` | `auth.py:204` | user / new user_id | `role`, `environment_id` | 0 |
| `upload_stored` | `platform_svc/src/platform_svc/api/routes_platform.py:147` | upload / upload_id | `use_case_id`, `sha256`, `size_bytes`, `pii_findings` | 5 |
| `pii_blocked` | `routes_platform.py:147` | upload / upload_id | as above; findings are column, kind, count (no values) | 0 (asserted by test `tests/test_v1_e2e.py::test_pii_upload_is_blocked_and_audited`) |
| `campaign_folder_selected` | `optimization_svc/src/optimization_svc/api/routes.py:125` | upload / upload_id | `folder_id`, `input_id`, `manifest_sha256`, `files`, `objective`, `excluded_files` (PII-excluded files) | 2 |
| `feedback_recorded` | `routes_platform.py:170` | run / run_id | `rating` | 0 |
| `run_started` | `plan_runs.py:341` | run / run_id | `use_case_id`, `upload_id` | 7 |
| `optimization_context_loaded` | `optimization_svc/src/optimization_svc/services/pipeline.py:285` | run / run_id | `memory_rows`, `memory_basis`, `playbook` | Not in the reported counts |
| `plan_generated` (strategy) | `strategy_svc/src/strategy_svc/services/pipeline.py:188` | run / run_id | `version`, `provider`, `fallback`, `memory_campaigns` | 5 (both services) |
| `plan_generated` (optimization) | `optimization_svc/src/optimization_svc/services/pipeline.py:318` | run / run_id | `version`, `provider`, `fallback`, `verdict`, `code_signal`, `memory_cited` | (included above) |
| `run_needs_review` | `plan_runs.py:229` | run / run_id | `code` | 2 |
| `run_failed` | `plan_runs.py:235,241,248` | run / run_id | `code` | 0 |
| `chat_turn` | `plan_runs.py:432` | run / run_id | `regenerated`, `plan_version`, `message_chars` (no message text) | 2 |
| `plan_regenerated` (optimization only) | `optimization_svc/src/optimization_svc/services/chat.py:126` | run / run_id | `version`, `parent_version`, `verdict`, `valid` | 0 |
| `plan_approved` | `plan_runs.py:485` | approval / approval_id | `plan_version`, `plan_sha256` | 1 |
| `export_created` | `plan_runs.py:487` | run / run_id | `file` | 1 |
| `export_downloaded` | `plan_runs.py:513` | run / run_id | `bytes` | 1 |
| `memory_row_added` | `optimization_svc/src/optimization_svc/api/routes.py:48` | optimization_memory / memory_id | `approval_id`, `plan_version`, `verdict`, `planner_notes` (count) | 0 |
| `post_approval_failed` | `plan_runs.py:499` | run / run_id | `error_type` | 0 |

## 3. Mapping to the AUD-04 list

| AUD-04 item | Action(s) | Status |
|---|---|---|
| Login | `login` | Implemented, seen |
| Failed login | `login_failed` | Implemented, seen. Note: the typed username is stored as `entity_id`; it may hold a personal name or email typed by mistake |
| Upload | `upload_stored`, `campaign_folder_selected` | Implemented, seen |
| PII block | `pii_blocked`; folder-level exclusions inside `campaign_folder_selected.excluded_files` | Implemented, tested, not seen in demo data |
| Run start and finish | `run_started`; finish = `plan_generated`, `run_needs_review`, `run_failed` | Implemented. No single "run finished" action with duration |
| Chat turn | `chat_turn` | Implemented, seen |
| Plan version | `plan_generated` (v1), `plan_regenerated` (optimization chat) | Partial: a strategy version made in chat is only visible as `chat_turn.regenerated = true` |
| Approval | `plan_approved` | Implemented, seen |
| Export | `export_created`, `export_downloaded` | Implemented, seen |
| Feedback | `feedback_recorded` | Implemented, not seen (0 feedback rows) |
| Admin change | `user_created` | Partial: no user update, deactivate or role change exists in V1; configuration lives in env files and is not audited |
| Environment switch | `environment_switched` | Implemented, tested by call (`tests/test_v1_e2e.py::test_admin_switch_and_admin_panel`), audit row not asserted; not seen in demo data |

## 4. AUD-01 to AUD-13 status notes

| ID | Status | Evidence / gap |
|---|---|---|
| AUD-01 trace and run id end to end | Partial | `runs.trace_id` on every run (DB check 6); `X-Request-Id` on every response (`platform_svc/src/platform_svc/api/http.py:34-39`); `run_id` in run log lines. Error envelope sets `trace_id: null` (`http.py:18`); no trace id passed from frontend to services; request logs not per line |
| AUD-02 one `llm_calls` row per call | Partial | One row per attempt result incl. repair (`plan_runs.py:184-214`). Missing tokens: the OpenRouter adapter returns `input_tokens`, `output_tokens` (`platform_svc/src/platform_svc/llm/openrouter.py:87-92`) but `record_llm` does not store them |
| AUD-03 lineage export to source | Partial | `trace_links` chain for optimization (doc 19 section 1; test `optimization_svc/tests/test_optimization_api.py::test_trace_and_audit_cover_the_run`); strategy relies on `runs.upload_id`, `llm_calls.run_id`; export link is a file name, not a hash |
| AUD-04 | Partial | Section 3 |
| AUD-05 who, what, when, where | Partial | User, tenant, action, object, UTC time, request id stored. Role not stored (only via `users` join); no before/after values except `environment_switched.from`; no client IP; UI shows browser local time (`frontend_svc/src/format.js:30`), not IST |
| AUD-06 plan versions and exports immutable | Partial | No `UPDATE` or `DELETE` on `plan_versions`, `approvals`, `audit_events` in code (code search); `plan_sha256` stored and copied to approval; export file hash **not** stored (`runs.export_uri` only); object store has no write-once setting |
| AUD-07 append-only | Missing (enforcement) | Append-only by code convention only. No triggers or grants in migrations; SQLite has none; `deployment/db/create_database.ps1:137` grants `ALL` on schema to the owner role |
| AUD-08 cannot be silently turned off | Partial | No switch to disable audit exists in code; but env and log configuration changes are not themselves logged |
| AUD-09 retention and access | Partial | Read limited to admins of the active environment (`routes_platform.py:219-237`); retention not set (Q-022 open; `doc/governance/11_governance_guardrails.md` section 4 proposes 24 months for traces) |
| AUD-10 audit report on request | Missing | No extract endpoint by client, period or plan (governance endpoint returns latest 500) |
| AUD-11 clock and time zone | Partial | UTC stored everywhere; NTP is a platform default in AWS and GCP (Not verified); IST not shown in UI |
| AUD-12 deployed version maps to commit and approval | Partial | Image tag = 12-character commit SHA (`.github/workflows/deploy-dev.yml:130-138`); demo promotion uses GitHub environment `demo` (`deploy-demo.yml:75`). Approver record and image digest storage Not verified |
| AUD-13 instructions and decisions to docs and tests | Partial | `doc/compliance/audit_requirement_traceability_matrix.md` |

## Gaps and open actions

1. Store token counts and an export sha256 (small code change in `record_llm` and `approve`).
2. Add a database-level append-only control (revoke `UPDATE`, `DELETE` on audit tables for the app role in PostgreSQL; trigger that rejects changes).
3. Add `plan_regenerated` for strategy chat, a `run_finished` action with duration, and before/after values for admin changes.
4. Decide whether `login_failed` should store a hash of the typed username instead of the text (privacy owner).
5. Agree retention with Legal (Q-022) and add an audit extract (AUD-10).
