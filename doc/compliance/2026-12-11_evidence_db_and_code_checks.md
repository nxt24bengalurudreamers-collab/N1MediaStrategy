# Evidence: read-only checks on data, tables and code (2026-12-11)

Status: **Evidence record (added 2026-12-11, about 05:30 IST).** Closed: later checks go in a new dated file.
Checklist items covered: PRV-04, PRV-05, PRV-06, PRV-07, PRV-08, PRV-10, DGV-03, DGV-10, SEC-05, SEC-06, SEC-07, SEC-09, IAM-02, IAM-03, IAM-05, IAM-07, IAM-08, AIG-05, AIG-06, AIG-07, AIG-11, AIG-14, AIG-17, EXP-01, AUD-01, AUD-02, AUD-03, AUD-04, AUD-05, AUD-06, TST-01, TST-02
Owner role: Release owner (evidence); each domain owner judges the status.

## 1. How the checks were run

- **Database:** the local demo database `localOnly/control.db` (SQLite; `DATABASE_URL` in each service `.env`), opened read-only (`file:...?mode=ro`). Nothing was written. The cloud target is PostgreSQL `media_engine_v1`; these results describe the local demo data only.
- **Stored LLM artefacts:** the 26 prompt and response files under `localOnly/nike/*/output/*/llm/`, scanned for email, IPv4 and phone-number patterns.
- **Code and git:** text search of `*/src`, `frontend_svc/src`, `deployment/`, and `git ls-files` / `git grep` on tracked files.
- No product code, configuration or existing document was changed. The queries below are given so the check can be repeated.

## 2. Database snapshot

| Table | Rows | | Table | Rows |
|---|---|---|---|---|
| environments | 2 (nike, target) | | llm_calls | 11 |
| users | 5 | | approvals | 1 |
| sessions | 8 | | feedback_ratings | 0 |
| uploads | 7 | | audit_events | 40 |
| runs | 7 | | trace_links | 55 |
| plan_versions | 7 | | optimization_kpi_rows | 1,560 |
| reasoning_traces | 28 | | optimization_input_files | 26 |
| chat_messages | 5 | | schema_migrations | 5 |

## 3. Results

| # | Check | Query or method (summary) | Result | Items | Reading |
|---|---|---|---|---|---|
| 1 | Four layers per plan version | `select run_id, plan_version, group_concat(layer) from reasoning_traces group by 1,2` | 7 of 7 plan versions have observed, analysed, proposed, justified | EXP-01 | Pass |
| 2 | Chat replies carry layers | `select role, count(*), sum(layers_json is null) from chat_messages group by role` | assistant 2, all with layers; user 3, none (expected) | EXP-01 | Pass |
| 3 | Plan versions hashed | `plan_versions.plan_sha256 is null` | 0 nulls; 5 valid, 2 invalid (validation recorded) | AUD-06, AIG-07 | Pass |
| 4 | Approval tied to exact plan | join `approvals` to `plan_versions` on run and version | 1 approval; hash equal; plan valid; tenant equal | AIG-14, AUD-06 | Pass |
| 5 | No export without approval | runs with `export_uri` and no approved row in `approvals` | 0 | AIG-14 | Pass |
| 6 | Trace id on every run | `runs.trace_id is null or ''` | 0 | AUD-01 | Pass |
| 7 | Tenant consistency | child rows whose `environment_id` differs from their run (10 tables) | 0 in every table | IAM-05 | Pass (data level; not an access test) |
| 8 | LLM call records | `llm_calls` grouped by purpose, provider, model, prompt_version, status, fallback | provider, model, prompt version and `prompt_sha256` always set; 5 mock calls marked `fallback = 1` | AUD-02, AIG-05, AIG-17 | Pass; **gap**: no token counts, cost or region columns |
| 9 | Audit coverage | `select action, count(*) from audit_events group by action` | login 10, run_started 7, upload_stored 5, plan_generated 5, run_needs_review 2, logout 2, login_failed 2, chat_turn 2, campaign_folder_selected 2, plan_approved 1, export_created 1, export_downloaded 1 | AUD-04 | Partial: PII block, feedback, admin change and environment switch not seen in data (see `audit_event_catalogue.md`) |
| 10 | Audit fields | null actor or tenant | 2 rows without actor and tenant (failed logins, expected) | AUD-05 | Pass |
| 11 | Lineage links | `trace_links` by source, relation, target | run→upload, upload→optimization_input, input→dataframe, kpi_table→dataframe, kpi_table→llm_call, plan_version→llm_call | AUD-03 | Pass for optimization; strategy lineage relies on `runs.upload_id` and `llm_calls.run_id` |
| 12 | Password storage | prefix and length of `users.password_hash` | all `pbkdf2_sha256`, 90 characters; no plain text | IAM-02 | Pass |
| 13 | Session tokens | length of `sessions.token_hash` | 64-character hashes only | IAM-07 (part) | Pass |
| 14 | Roles and tenants | `users` role and environment | admin (no tenant), nike.admin, nike.planner, target.admin, target.planner | IAM-03 | Pass |
| 15 | PII on upload | `uploads` by `pii_status`; findings | strategy 4 clean; optimization 1 clean, 2 `files_excluded`: `12_DV360_Change_History.csv`, column "Changed By", kind email, 4 values | PRV-04 | Pass (scanner works on its patterns) |
| 16 | PII in stored prompts and responses | regex scan of 26 artefact files | 0 emails, 0 IPv4, 0 phone numbers | PRV-05 | Pass |
| 17 | PII in chat and audit | email pattern on `chat_messages.content`, `audit_events.detail_json` | 0 hits | PRV-06, PRV-10 | Pass (logs on disk not scanned) |
| 18 | Aggregation level sent to analysis | `optimization_kpi_rows` by dimension, min source `row_count` | 13 dimensions (age, gender, country, region, device_type, time_of_day, exchange, creative, line_item, insertion_order, inventory_source, environment, all); smallest row built from 10 source rows; 1,074 of 1,560 rows in the LLM view | PRV-07, PRV-08 | Pass for this data; **gap**: no small-cell rule in code |
| 19 | Dataset version per input | `uploads.sha256`, `optimization_input_files.file_sha256`, `optimization_inputs.manifest_sha256` | present on every row | DGV-03 | Pass |

## 4. Code and repository checks

| # | Check | Evidence | Result | Items |
|---|---|---|---|---|
| 20 | No secrets tracked | `git ls-files` shows only `*.env.example`; `git grep` for key patterns (OpenRouter, OpenAI-style, AWS access key, private key) | 0 hits | SEC-09 |
| 21 | Seed users hold no passwords | `platform_svc/config/seed_users.json` keys: username, role, environment_id, password_env | Pass | IAM-02, SEC-09 |
| 22 | Password hashing | `platform_svc/src/platform_svc/services/auth.py:24-27`; iterations `AUTH_PBKDF2_ITERATIONS` default 310,000 (`common/settings.py:78`) | Pass | IAM-02 |
| 23 | Login lockout | `auth.py:63-69,112` (429 `RATE_LIMITED`, `LOGIN_MAX_FAILURES`) | Pass (lockout; alerting not verified) | IAM-08 |
| 24 | Admin routes server-side | `require_admin` on environment switch, admin analytics, AI ops, governance, users (`api/routes_platform.py:62,177,205,220,241,254`) | Pass | IAM-03 |
| 25 | Answer keys rejected | `routes_platform.py:117-118` (`ANSWER_KEY_FILE_REJECTED`); campaign folder skips `_` folders (`optimization_svc/.../ingest/campaign_folder.py:46`) | Pass | DGV-10 |
| 26 | Upload size limit | `routes_platform.py:124` (`MAX_UPLOAD_MB`, default 25) | Pass | SEC-06 (part) |
| 27 | Macro-enabled files | `strategy_svc/src/strategy_svc/ingest/extractors.py:102` accepts `.xlsm` | **Gap** (openpyxl does not run macros, but the check asks for rejection) | SEC-06 |
| 28 | Safe rendering in UI | no `dangerouslySetInnerHTML` or `innerHTML` in `frontend_svc/src` | Pass | SEC-05 (part) |
| 29 | Excel formula injection | no escaping of cells starting with `= + - @` found in export code | **Gap** | SEC-05 |
| 30 | No write-back | no `writeback` / `write_back` path in any service | Pass | AIG-11 |
| 31 | Deterministic settings | `temperature 0` in openrouter, dentsu, bedrock and gcp adapters | Pass | AIG-06 |
| 32 | PII scanner coverage | `platform_svc/src/platform_svc/services/pii.py:13-15`: email, phone, card only | **Gap**: no IP, device, cookie or user-id patterns; no header-name rules | PRV-04 |
| 33 | Log redaction | no redaction or masking filter found in `*/src` | **Gap** | PRV-10 |
| 34 | Web headers | `deployment/docker/frontend/default.conf.template`: nosniff, `X-Frame-Options DENY`, `Referrer-Policy no-referrer`; no CSP or HSTS | Partial | SEC-07 |
| 35 | Test suites present | `pytest --collect-only` over the three services | 84 tests collected | TST-01, TST-02 |

## 5. Gaps found (input for the next checklist run)

1. `.xlsm` accepted by the strategy extractor (SEC-06).
2. No formula-injection escaping in Excel exports (SEC-05).
3. PII scanner covers email, phone and card numbers only (PRV-04).
4. No redaction filter in application logging (PRV-10).
5. No small-cell suppression rule (PRV-08); current data passes because rows are aggregated delivery stats.
6. `llm_calls` lacks token counts, cost and region (AUD-02, OBS-12, LEG-06).
7. Audit actions for PII block, feedback, admin change and environment switch not yet seen in data (AUD-04).
8. No Content-Security-Policy or HSTS header (SEC-07).

These are recorded only. No fix was made, by instruction (add-only round).
