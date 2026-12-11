# Platform shared controls reference (V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: DOC-01 (support), DOC-05 (support), AUD-04 (support), AIG-17 (support)
Owner role: Platform developer

What `platform_svc` gives to `strategy_svc` and `optimization_svc`, with code and configuration. Paths are under `platform_svc/src/platform_svc/` unless stated. Full variable list: `doc/architecture/06_config_env_vars.md`; each service's `.env.example` holds the names (never commit values). Settings loader: `common/settings.py` (all values from environment variables; no secret has a default).

## 1. HTTP shell, request ids, error envelope

| What | Code | Config |
|---|---|---|
| One FastAPI builder for all services; `/health`; OpenAPI at `/api/docs` and `/api/openapi.json` | `api/http.py` `create_service_app` | `PLATFORM_PORT`, `STRATEGY_PORT`, `OPTIMIZATION_PORT` |
| Request id per call (`X-Request-Id`, taken from the caller or generated) | `api/http.py` middleware | — |
| Error envelope `{error: {code, message, request_id, trace_id, details}}`; validation errors list field and rule, never the value; unhandled errors give `500 INTERNAL_ERROR` with no stack trace | `api/http.py` handlers, `common/helpers.py` `ApiError` | — |
| JSON log line per event; prompts, file contents and secrets must not be passed | `common/helpers.py` `log_event` | — |

## 2. Auth, roles and sessions

| What | Code | Config |
|---|---|---|
| Username and password sign-in; PBKDF2-SHA256 password hash with salt | `services/auth.py` `hash_password`, `login` | `AUTH_MODE` (`stub`), `AUTH_PBKDF2_ITERATIONS` (310000) |
| Bearer token; only its SHA-256 is stored in `sessions`; expiry | `services/auth.py` | `SESSION_TTL_HOURS` (8) |
| Failed-login lockout per username (10-minute window, process memory) | `services/auth.py` `_check_rate_limit` | `LOGIN_MAX_FAILURES` (5) |
| Roles `admin`, `end_user`; `require_admin` on admin routes; client admin limited to own environment | `services/auth.py`, `api/routes_platform.py` | — |
| Seed users from config; each password read from a named env variable | `services/bootstrap.py`, `services/auth.py` `seed` | `SEED_USERS_FILE`, `SEED_PASSWORD_*` |
| Create user (admin) | `api/routes_platform.py`, `tools/create_user.py` | — |

## 3. Tenant scoping

| What | Code | Config |
|---|---|---|
| Environment registry | `config/environments.json` | `ENVIRONMENTS_FILE` |
| Active environment on the session; admin switch audited | `services/auth.py` `switch_environment` | — |
| Every query filters on `environment_id` (runs, uploads, plan versions, chat, approvals, admin views) | `services/plan_runs.py` `_run_for`, `api/routes_platform.py` | — |
| Object store keys `<environment_id>/<service>/<input or output>/...`; path traversal refused | `common/store.py` | `OBJECT_STORE_BASE_URI` (local `localOnly`, or `s3://`), `OBJECT_STORE_ENDPOINT` |
| Use cases enabled per environment (file read on every request) | `services/usecases.py` | `USE_CASES_FILE` |

Isolation is logical in one database (`doc/architecture/12_v1_demo_build_spec.md` section 5.3).

## 4. Uploads and PII scan

| What | Code | Config |
|---|---|---|
| Use-case file types, empty and size checks, `_answer_key` refusal | `api/routes_platform.py` `upload` | `MAX_UPLOAD_MB` (25) |
| PII scan of headers and cells: emails, phone numbers (with `+`, brackets or separators), Luhn-valid card numbers in non-id columns, filled identifier columns (email, phone, mobile, SSN, passport, date of birth, first, last or full name, home address, postcode) | `services/pii.py` `scan_table` | `PII_SCAN_ON_UPLOAD` (true) |
| Blocked file not stored; findings (column, kind, count) stored and audited `pii_blocked` | `api/routes_platform.py` | — |
| Campaign folders: same scan per CSV; flagged files excluded | `optimization_svc/.../api/routes.py` | — |

Caveat: `_tabular_for_scan` opens only `.xlsx` as a workbook. Other accepted types (`.xlsm`) are decoded as text, so workbook cells are likely not scanned. Not verified by test.

## 5. Run engine

| What | Code | Config |
|---|---|---|
| Generic routes per service: create run, get run, plan, versions, chat, approval preview, approval, export | `services/plan_runs.py` `build_router` | — |
| Background thread per run; stage state saved at every change for UI polling | `services/plan_runs.py` `RunContext`, `launch` | — |
| Outcomes: `succeeded`, `needs_review` (invalid version saved), `failed` (error code and message; no stack trace) | `services/plan_runs.py` `launch` | — |
| Runs left `queued` or `running` at start-up are marked `failed` `INTERRUPTED` | `services/plan_runs.py` `recover_interrupted` (called by each service `main.py`) | — |
| Plan versions: JSON file plus `plan_versions` row with SHA-256, `valid`, validation | `RunContext.save_version` | — |
| Four layers: one `reasoning_traces` row per layer per version | `RunContext.save_version` | — |
| No cancel of a running run | — | — |

## 6. Plan contract validation

| What | Code | Status |
|---|---|---|
| Layer names `observed`, `analysed`, `proposed`, `justified` | `schemas/plan_contract.py` `LAYERS` | Used by `save_version` |
| Chat answer schema check (`schemas/chat_response_schema_v1.json`) | `schemas/plan_contract.py` `schema_errors`, called by both chat services | In use |
| Plan schema (`schemas/plan_schema_v1.json`) and `four_layers_missing` | `schemas/plan_contract.py` | **Defined but not called** by any pipeline or test (search on 2026-12-11). Plans are assembled by code and checked by each service's own checks |
| Budget and content checks | `strategy_svc/.../services/plan.py` `checks`, `optimization_svc/.../services/proposal.py` | In use; blocking codes `BUDGET_EXCEEDED`, `BUDGET_CHANGED` |

## 7. Approvals and export

| What | Code | Config |
|---|---|---|
| Preview: version, budget, channel split or action count, highlights, warnings | `plan_runs.py` `approval_preview` | — |
| Approve only a `succeeded` run, its current and valid version; `STALE_PLAN_VERSION` if it changed | `plan_runs.py` `approve` | — |
| `approvals` row with approver, version, `plan_sha256`, optional comment | `plan_runs.py` | — |
| Excel built at approval and stored; download only when approved (`APPROVAL_REQUIRED`) | `plan_runs.py` `export`; writers in each service; shared helper `services/plan_export.py` | — |
| Follow-up hook after approval (optimization memory row); failure audited, approval kept | `plan_runs.py` `on_approved` | — |
| No write-back to any ad platform; no platform credentials exist in code | — | — |

## 8. Audit and trace links

| What | Code |
|---|---|
| Append-only `audit_events` writer (actor, environment, action, entity, request id, JSON detail) | `services/audit.py` |
| Actions: see `doc/api/09_api_contract.md` section 8 and `frontend_svc/doc/admin_guide.md` section 5 | various |
| Provenance links (source, relation, target) in `trace_links`: run uses upload; chat replies; LLM calls; versions created; approval and export | `services/trace.py` `add_link`; used in `plan_runs.py` and the optimization pipeline |
| LLM call records: purpose, provider, model, prompt version, prompt SHA-256, prompt and response file URIs, status, error code, latency, sizes, fallback | `RunContext.record_llm` |

## 9. LLM adapters and failover

| What | Code | Config |
|---|---|---|
| Provider chosen per service from its `.env` | `llm/core.py` `make_provider` | `LLM_PROVIDER` (`mock`, `openrouter`, `dentsu_gpt`, `bedrock`, `gcp_vertex`), `LLM_MODEL` |
| Dentsu GPT-compatible gateway | `llm/dentsu.py` | `LLM_BASE_URL`, `LLM_API_KEY` (secret), `LLM_API_VERSION`, `LLM_SERVICE_LINE`, `LLM_BRAND`, `LLM_PROJECT` |
| OpenRouter | `llm/openrouter.py` | `OPENROUTER_API_KEY` or `OpenRouter_APIkey` (secret), `OPENROUTER_ENDPOINT`, `OPENROUTER_MODEL`, `OPENROUTER_API_TYPE`, `OPENROUTER_JSON_MODE`, `OPENROUTER_SITE_URL`, `OPENROUTER_APP_TITLE` |
| AWS Bedrock | `llm/bedrock.py` | `AWS_REGION`, AWS default credential chain |
| Google Vertex AI | `llm/gcp.py` | `GCP_PROJECT_ID`, `GCP_LOCATION`, `GCP_SERVICE_ACCOUNT_FILE` (secret path) |
| Mock (offline, deterministic) | `llm/mock.py` with each service's responder | — |
| Retries for transient errors with back-off; then fallback provider; `fallback = true` stored; failure raises `LLMFailed` with a code | `llm/core.py` `call_llm` | `LLM_MAX_RETRIES` (2), `LLM_TIMEOUT_SECONDS` (60), `LLM_MAX_OUTPUT_TOKENS` (8000), `LLM_FALLBACK_PROVIDER` (`none`) |
| JSON extraction from model text | `llm/core.py` `extract_json` | — |

## 10. Start-up

- `services/bootstrap.py` `prepare`: applies all `*.sql` migrations of the three services once each (`common/db.py` `migrate`, table `schema_migrations`), then seeds environments and users. Run by the platform process only.
- There is **no start-up validation** that stops a service on a missing or invalid variable (REL-07). `platform_svc/tools/check_environment.py` prints which variables are set, hiding secrets.
- Feature flags listed in `doc/architecture/06_config_env_vars.md` section 5 (for example `FEATURE_WRITEBACK`) are not read by the code; write-back does not exist at all.

## Gaps and open actions

1. Call the plan schema and `four_layers_missing` before `save_version`, so an empty layer fails validation (EXP-01). Owner: platform developer.
2. Start-up validation of required variables (REL-07). Owner: platform developer.
3. Confirm and fix the `.xlsm` PII-scan path. Owner: platform developer.
4. Lockout state in memory only; no alert (IAM-08).
5. No run cancel route (UXA-05).
6. No token, cost or region fields in `llm_calls` (OBS-13).
