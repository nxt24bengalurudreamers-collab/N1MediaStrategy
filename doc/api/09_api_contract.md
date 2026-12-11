# 09 — API Contract (V1, as built)

Status: **Reference of the implemented API, derived from the code on 2026-12-11.** Replaces the earlier proposal text of
this file. Source of truth: `platform_svc/src/platform_svc/api/` (`http.py`, `routes_platform.py`),
`platform_svc/src/platform_svc/services/plan_runs.py` (`build_router`, shared run routes),
`strategy_svc/src/strategy_svc/api/routes.py`, `optimization_svc/src/optimization_svc/api/routes.py`,
request models in `platform_svc/src/platform_svc/models/requests.py`.

Real request and response bodies for every endpoint: [api_payload_samples_v1.md](api_payload_samples_v1.md).
End-to-end optimization call sequence: [api_sequence_optimization_v1.drawio](api_sequence_optimization_v1.drawio).
Tables behind the API: [../data/07_data_model_erd.md](../data/07_data_model_erd.md). Field meanings:
[../data/data_dictionary_v1.md](../data/data_dictionary_v1.md).

## 1. Services, base URLs and ports

| Service | Process (`uvicorn`) | Base path | Local port (env var, template value) | Cloud |
|---|---|---|---|---|
| platform_svc | `platform_svc.main:app` | `/api/platform/v1` | `PLATFORM_PORT` (8100) | Load balancer rule `/api/platform`, `/api/platform/*` |
| strategy_svc | `strategy_svc.main:app` | `/api/strategy/v1` | `STRATEGY_PORT` (8101) | `/api/strategy`, `/api/strategy/*` |
| optimization_svc | `optimization_svc.main:app` | `/api/optimization/v1` | `OPTIMIZATION_PORT` (8102) | `/api/optimization`, `/api/optimization/*` |
| frontend_svc | Vite dev server | `/` | `FRONTEND_PORT` (5190) | Default rule of the load balancer |

- Locally, each API binds to `127.0.0.1` (`scripts/run_service.py`). The Vite dev server proxies `/api/platform`,
  `/api/strategy` and `/api/optimization` to the three ports (`frontend_svc/vite.config.js`), so the browser uses one
  origin. In the cloud the load balancer routes the same prefixes (`deployment/infra/aws/alb.tf`).
- Every service also serves `GET /health`, `GET /api/docs` (Swagger UI) and `GET /api/openapi.json` on its own port.
  These three are not under the `/api/<service>/v1` prefix, so the local proxy and the load balancer rule do not
  forward `/api/docs` or `/api/openapi.json` of the three services to one origin; call each port directly.
- The platform process applies all migrations at start-up (`platform_svc.services.bootstrap.prepare`). Start it first.
- Strategy and optimization mark their runs left `queued` or `running` by a stopped process as `failed` with
  `INTERRUPTED` at start-up (`plan_runs.recover_interrupted`).

## 2. Conventions

| Topic | Rule (as implemented) |
|---|---|
| Format | JSON in and out, UTF-8. One exception each way: `POST /uploads` takes `multipart/form-data`; `GET /runs/{run_id}/export` returns an `.xlsx` file |
| Auth | `Authorization: Bearer <token>`. Token from `POST /api/platform/v1/auth/login`. The same token works on all three APIs (they share the `sessions` table) |
| Request id | The caller may send `X-Request-Id`; otherwise the server creates `req_<16 hex>`. Always returned as response header `X-Request-Id` and in `error.request_id` |
| Trace id | Each run has `trace_id` (`trc_<16 hex>`), returned by `POST /runs` and `GET /runs/{run_id}`. `error.trace_id` is always `null` in V1 |
| IDs | `<prefix>_<16 hex>`: `usr`, `upl`, `inp`, `run`, `trc`, `pv`, `msg`, `llm`, `apr`, `fbk`, `aud`, `lnk`, `dfr`, `kpt`, `kpr`, `pln`, `om` (memory rows from approvals). Seed memory rows use `OM-SEED-nnn` |
| Time | ISO-8601 UTC text with microseconds, for example `2026-12-10T23:44:02.884605+00:00` |
| Versioning | In the path (`/v1`). Plan documents carry `schema_version` (`strategy_plan.v2`, `optimization.v1`) and `plan_meta.provider.prompt_version` (`strategy.v2`, `optimization.v3`) |
| Async | `POST /runs` returns **202** at once; the pipeline runs in a background thread (daemon) in the service process. Poll `GET /runs/{run_id}` (the UI polls every 1 s) until `status` is `succeeded`, `needs_review` or `failed` |
| Writes to media platforms | None. No endpoint writes to DV360 or any other media platform; approval only produces the Excel file |

## 3. Authentication, roles and environment scoping

| Item | Rule |
|---|---|
| Login | `POST /api/platform/v1/auth/login {username, password}`. Password hash PBKDF2-SHA256 (`AUTH_PBKDF2_ITERATIONS`, default 310000). Returns an opaque token (`secrets.token_urlsafe(32)`); only its SHA-256 is stored (`sessions.token_hash`) |
| Session | Lifetime `SESSION_TTL_HOURS` (default 8). `POST /auth/logout` deletes the session row. Expired rows stay in the table (rejected on use) |
| Rate limit | `LOGIN_MAX_FAILURES` (default 5) failed logins per username in 10 minutes give `429 RATE_LIMITED`. Counted in process memory of the platform process (reset on restart, not shared between instances) |
| Roles | `admin` and `end_user` (`users.role`). Admin with `environment_id = NULL` is a global admin (sees and switches to every active environment). Admin with an `environment_id` is a client admin (own environment only) |
| Role checks | Only the `/admin/*` routes and `POST /session/environment` need `admin`. Every other authenticated route accepts both roles, including approval |
| Active environment | Each session has `active_environment_id`. Login sets it to the user's home environment (global admin: the first active environment by id). Admins change it with `POST /session/environment` |
| Scoping | Every read and write of runs, uploads, plans, chat, approvals, feedback, admin views, analysis, pivots, trace and memory rows from approvals filters on the active environment. A run of another environment answers **404 NOT_FOUND** (not 403). Exception: memory rows with `source = synthetic_seed` are shared reference data visible in every environment |
| Use cases | `platform_svc/config/demo_use_cases.json` (`USE_CASES_FILE`). A use case is usable only when the active environment is in its `enabled_environments` |

## 4. Error envelope

Every error from every service has this body and the `X-Request-Id` header (`platform_svc/api/http.py`):

```json
{"error": {"code": "STATE_CONFLICT", "message": "only a succeeded run can be approved",
           "request_id": "req_8a69b77aba5a7ca1", "trace_id": null, "details": {"status": "running"}}}
```

- Body validation errors (pydantic) give `422 VALIDATION_FAILED` with `details.fields = [{field, rule}]`. Input values
  are never echoed back.
- Any unhandled exception gives `500 INTERNAL_ERROR` with no stack trace; the type and path go to the JSON log with the
  request id.
- Errors inside the background pipeline do not reach the caller as HTTP errors. They end the run with
  `status = failed` or `needs_review` and an `error {code, message}` object on `GET /runs/{run_id}`.

### 4.1 Caller-visible error codes (HTTP)

| HTTP | Code | Raised by | When |
|---|---|---|---|
| 401 | `UNAUTHENTICATED` | `auth.py` | Missing or malformed bearer header, unknown or revoked token, expired session, inactive user, wrong login |
| 403 | `FORBIDDEN` | `auth.py`, `routes_platform.py` | Admin role required; admin may not switch to that environment; client admin tries to add an admin or a user of another environment |
| 404 | `NOT_FOUND` | many | Run, upload, plan version, use case, environment, campaign folder, brief facts or analysis not found in the active environment; stored object missing |
| 409 | `STATE_CONFLICT` | `plan_runs.py`, `auth.py` | Chat before a plan is ready; approval or preview of a run that is not `succeeded`; run already approved; latest version not valid; username exists |
| 409 | `STALE_PLAN_VERSION` | `plan_runs.py` | `plan_version` in the approval body is not the run's `current_version` (`details.latest_version`) |
| 409 | `APPROVAL_REQUIRED` | `plan_runs.py` | Export before approval |
| 422 | `VALIDATION_FAILED` | `http.py`, routes | Body or query fails validation; empty or oversized upload; upload belongs to another service or use case; password rules on user creation |
| 422 | `FILE_TYPE_NOT_ALLOWED` | `routes_platform.py` | Extension not in the use case's `accepts`; file cannot be read as a table for the PII scan |
| 422 | `ANSWER_KEY_FILE_REJECTED` | `routes_platform.py` | File name contains `_answer_key` |
| 422 | `PII_BLOCKED` | `routes_platform.py`, `plan_runs.py` | Upload holds direct identifiers (`details.upload_id`, `details.columns`, `details.findings`); run started on a blocked upload |
| 422 | `BRIEF_INVALID` | `campaign_folder.py`, `services/brief.py` | `GET /campaign-folders` or `POST .../select`: folder has no brief, more than one brief, or the brief cannot be parsed |
| 422 | `BUDGET_MISMATCH` | `services/brief.py` | `GET /campaign-folders` or `POST .../select`: IO budgets do not add to the total, or line budgets do not add to their IO |
| 429 | `RATE_LIMITED` | `auth.py` | Too many failed logins |
| 500 | `INTERNAL_ERROR` | `http.py`, `auth.py` | Unhandled exception; no active environment configured |
| 502 | `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED` | `services/chat.py` (both services) | Chat turn: the provider (and fallback) did not answer. Message: "the model did not answer; the plan is unchanged" |
| 400 | `VALIDATION_FAILED` | `common/store.py` | Stored URI with an unknown scheme or outside the store root (only on reads of stored objects) |

### 4.2 Run outcome codes (on `GET /runs/{run_id}` → `error.code`)

| Run status | Code | Source |
|---|---|---|
| `needs_review` | `LLM_INVALID_OUTPUT` | Model output still misses required parts after one repair retry (both services) |
| `needs_review` | `BUDGET_EXCEEDED` | Code budget checks fail (allocations above budget, totals that do not add up, negative line) |
| `needs_review` | `BUDGET_CHANGED` | Strategy: the plan changes the brief's total budget cell |
| `needs_review` | `BUDGET_NOT_FOUND` | Strategy: no total budget found in the brief |
| `failed` | `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED` | Provider failure after retries and the fallback provider (`platform_svc/llm/core.py`) |
| `failed` | `DATA_INVALID` | Optimization: CSV not UTF-8, empty CSV, or no line item source file (`OPTIMIZATION_LINE_ITEM_SOURCE`, default creative) |
| `failed` | `BRIEF_INVALID`, `BUDGET_MISMATCH` | Brief parser (`platform_svc/services/brief.py`): missing sheets or columns; IO or line budgets do not add up |
| `failed` | `VALIDATION_FAILED` | Optimization: the upload was not made through `POST /campaign-folders/{id}/select` |
| `failed` | `UNSUPPORTED_FORMAT` | Strategy: brief is not an Excel workbook |
| `failed` | `PLAYBOOK_MISSING`, `CONFIG_MISSING`, `MEMORY_MISSING`, `MEMORY_INVALID` | Configured file not found or malformed |
| `failed` | `INTERNAL_ERROR` | Any other exception in the pipeline |
| `failed` | `INTERRUPTED` | Service restarted while the run was `queued` or `running` |

A `needs_review` run with `current_version >= 1` keeps its invalid version; chat stays open so the planner can ask
for a corrected version. Approval needs `status = succeeded` and a valid current version.

## 5. Limits and pagination

There is no cursor pagination in V1. List endpoints take `limit` and return the newest first.

| Endpoint | Parameter | Default | Clamp |
|---|---|---|---|
| `GET /api/{strategy,optimization}/v1/runs` | `limit` | 50 | 1..200 |
| `GET /api/platform/v1/admin/ai-ops` | `limit` | 200 | 1..500 |
| `GET /api/platform/v1/admin/governance` | `limit` (per list) | 200 | 1..500 |
| `GET /api/optimization/v1/memory` | `limit` | 100 | 1..500 (`count` is before the limit) |
| `GET /runs/{run_id}/chat`, `/versions`, `/trace` | none | all rows | none |

| Input | Limit |
|---|---|
| Upload size | `MAX_UPLOAD_MB` (default 25 MB); empty file rejected |
| Chat `message` | 1..2000 characters; the prompt carries the last 10 messages of the run |
| Approval `comment` | up to 500 characters |
| Feedback | `rating` 1..5, `reason_code` up to 60, `comment` up to 1000 characters |
| New user | `username` 3..120 of `[a-z0-9._-]`, `password` at least 12 characters |
| `window_days`, `horizon_days` on `POST /runs` | 1..366 (accepted; not used by strategy or optimization v1) |

## 6. Endpoint catalogue

Role column: **none** = no token; **user** = any signed-in user (both roles); **admin** = role `admin`.
Every **user** or **admin** route can also return `401 UNAUTHENTICATED`, `422 VALIDATION_FAILED` (bad body or query)
and `500 INTERNAL_ERROR`; these three are not repeated in the error column.

### 6.1 Health and docs (all three services)

| Method | Path | Role | Purpose | Success |
|---|---|---|---|---|
| GET | `/health` | none | `{service, status: "ok", app_env, llm_provider}` (`llm_provider` is `null` on platform) | 200 |
| GET | `/api/docs` | none | Swagger UI of that service | 200 |
| GET | `/api/openapi.json` | none | Generated OpenAPI document of that service | 200 |

### 6.2 platform_svc (`/api/platform/v1`)

| Method | Path | Role | Purpose | Request body | Success | Errors |
|---|---|---|---|---|---|---|
| POST | `/auth/login` | none | Sign in; returns token and user with allowed environments | `{username, password}` | 200 `{token, user}` | 401 `UNAUTHENTICATED`, 429 `RATE_LIMITED`, 422 |
| POST | `/auth/logout` | user | Delete the session | none | 204 | 401 |
| GET | `/me` | user | Current user, active and home environment, allowed environments | none | 200 | 401 |
| GET | `/environments` | user | Environments this user may use | none | 200 `{items}` | 401 |
| POST | `/session/environment` | admin | Switch the session's active environment | `{environment_id}` | 200 `{active_environment_id}` | 403 `FORBIDDEN`, 404 `NOT_FOUND` |
| GET | `/use-cases` | user | Use cases enabled for the active environment (optimization items carry `defaults`) | none | 200 `{items}` | 401 |
| POST | `/uploads` | user | Upload one file for a use case; PII scan; store in object store | multipart: `file`, `use_case_id` | 201 `{upload_id, use_case_id, service, filename, size_bytes, sha256, pii_status, storage_uri}` | 404 `NOT_FOUND`, 422 `FILE_TYPE_NOT_ALLOWED`, `ANSWER_KEY_FILE_REJECTED`, `VALIDATION_FAILED`, `PII_BLOCKED` |
| POST | `/feedback` | user | Rate a run 1..5 | `{run_id, rating, reason_code?, comment?}` | 201 `{feedback_id}` | 404 `NOT_FOUND` |
| GET | `/admin/analytics` | admin | Run, approval, LLM and feedback counts for the active environment | none | 200 | 403 |
| GET | `/admin/ai-ops` | admin | Latest LLM calls and error-code counts | query `limit` | 200 `{items, error_codes}` | 403 |
| GET | `/admin/governance` | admin | Latest audit events, uploads (with PII findings) and approvals | query `limit` | 200 `{audit_events, uploads, approvals}` | 403 |
| GET | `/admin/users` | admin | Users (global admin: all; client admin: own environment) | none | 200 `{items}` | 403 |
| POST | `/admin/users` | admin | Create a user (client admin: end users of own environment only) | `{username, role, environment_id?, password}` | 201 `{user_id}` | 403 `FORBIDDEN`, 409 `STATE_CONFLICT`, 422 `VALIDATION_FAILED` |

### 6.3 Shared run routes (strategy and optimization)

Built once by `platform_svc.services.plan_runs.build_router(service, ...)` and mounted at `/api/strategy/v1` and
`/api/optimization/v1`. `{svc}` below is `strategy` or `optimization`.

| Method | Path | Role | Purpose | Request body | Success | Errors |
|---|---|---|---|---|---|---|
| POST | `/api/{svc}/v1/runs` | user | Create a run from an upload and start the pipeline in a background thread | `{upload_id, use_case_id, window_days?, horizon_days?}` | 202 `{run_id, trace_id, status: "queued", use_case_id, status_url}` | 404 `NOT_FOUND` (upload, use case), 422 `VALIDATION_FAILED` (other service or use case), 422 `PII_BLOCKED` |
| GET | `/api/{svc}/v1/runs` | user | Runs of this service in the active environment, newest first | query `limit` | 200 `{items: [run]}` | 401 |
| GET | `/api/{svc}/v1/runs/{run_id}` | user | Run status, stages, version, approval status, error, provider, params | none | 200 run | 404 |
| GET | `/api/{svc}/v1/runs/{run_id}/plan` | user | Plan document of the current version, or `?version=N` | query `version` | 200 plan document | 404 (no plan yet, version not found) |
| GET | `/api/{svc}/v1/runs/{run_id}/versions` | user | Version list `{version, parent_version, change_request, valid, created_at, plan_sha256}` | none | 200 `{items}` | 404 |
| GET | `/api/{svc}/v1/runs/{run_id}/chat` | user | Chat history (user and assistant messages, with four layers) | none | 200 `{items}` | 404 |
| POST | `/api/{svc}/v1/runs/{run_id}/chat` | user | One chat turn: answer, or regenerate a new plan version | `{message}` | 200 `{message_id, reply, layers, regenerated, plan_version, warnings}` | 404, 409 `STATE_CONFLICT`, 502 `LLM_*` |
| POST | `/api/{svc}/v1/runs/{run_id}/approval/preview` | user | Highlights and budget of the latest valid version for the confirm dialog | none | 200 `{plan_version, highlights, budget, channel_split, actions_count, warnings}` | 404, 409 `STATE_CONFLICT` |
| POST | `/api/{svc}/v1/runs/{run_id}/approval` | user | Record the approval, write the Excel file, run `on_approved` | `{plan_version, decision: "approve", comment?}` | 201 `{approval_id, plan_version, export: {file_name, download_url}}` (+ `memory_id` on optimization) | 404, 409 `STATE_CONFLICT`, `STALE_PLAN_VERSION`, 422 |
| GET | `/api/{svc}/v1/runs/{run_id}/export` | user | Download the approved Excel file | none | 200 `.xlsx`, `Content-Disposition: attachment; filename="{svc}_final_plan_{run_id}.xlsx"` | 404, 409 `APPROVAL_REQUIRED` |

Behaviour that applies to the shared routes:

| Rule | Detail |
|---|---|
| Chat gate | `status` in (`succeeded`, `needs_review`) and `current_version >= 1`. Otherwise 409 `STATE_CONFLICT` with `details.status` |
| Chat regeneration | A valid new version moves the run to `succeeded`; a version that fails the code checks is saved with `valid = false` and moves the run to `needs_review` (`error.code` = check code). A model answer that is not usable returns 200 with `warnings: ["invalid_chat_output"]` and no new version |
| Approval gate | `status = succeeded`, `approval_status != approved`, `plan_version == current_version`, current version `valid` |
| On approval | Writes `approvals`, the Excel file in the object store (`<env>/<svc>/output/<run_id>/final_plan_<run_id>.xlsx`), `runs.approval_status = approved`, `runs.export_uri`, audit `plan_approved` and `export_created`, trace links `approved_as` and `exported_as`. Then `on_approved` (optimization only): one `optimization_memory` row. A failure in `on_approved` does not undo the approval; the response then has `post_approval_error` |

### 6.4 strategy_svc only (`/api/strategy/v1`)

| Method | Path | Role | Purpose | Request body | Success | Errors |
|---|---|---|---|---|---|---|
| GET | `/runs/{run_id}/brief-facts` | user | The `strategy_brief_facts` row of the run (profile and sheet summary in `facts`) | none | 200 | 404 (run, or facts not yet written) |
| GET | `/ml/timing-forecast/spec` | user | ML timing tool definition (OpenAI-compatible function) and active settings | none | 200 `{tool, enabled, models, start_shift_max_days, min_uplift_pct, timeout_seconds}` | 401 |
| POST | `/ml/timing-forecast` | user | Run the ML timing forecast (doc `21_ml_timing_forecast_v1.md`). Synthetic history; nothing stored | `{domain, flight_start, subdomain?, objective?, market?, flight_end? or flight_days?, channels?, stages?}` | 200 `{tool, tool_version, status, inputs, layers: {observed, analysed, proposed, justified}, timing_ms}` | 401, 422 `ML_INPUT_INVALID`, 503 `ML_UNAVAILABLE` |

Strategy stages (`runs.stages_json`): `uploading`, `extracting_text`, `loading_context`, `calling_llm`,
`parsing_llm_output`, `validating`, `saved`. Model calls per run: `strategy_plan`, then `strategy_line_items` (each
with one repair retry). Chat calls: `strategy_chat`, plus `strategy_line_items` when the plan is regenerated.

### 6.5 optimization_svc only (`/api/optimization/v1`)

| Method | Path | Role | Purpose | Request body | Success | Errors |
|---|---|---|---|---|---|---|
| GET | `/campaign-folders` | user | Campaign folders under `CAMPAIGN_FOLDERS_ROOT` that hold a media brief and whose `DSnn` prefix matches an optimization use case enabled for the environment | none | 200 `{items: [{folder_id, folder_name, use_case_id, label, brief_file, advertiser, market, objective, csv_files}]}` | 422 `BRIEF_INVALID`, `BUDGET_MISMATCH` (one bad folder fails the whole list) |
| POST | `/campaign-folders/{folder_id}/select` | user | PII scan of every CSV, file and manifest hashes, brief facts; writes `uploads` and `optimization_inputs`; returns the `upload_id` for `POST /runs` | none | 201 `{upload_id, input_id, folder_id, folder_name, use_case_id, label, brief_file, objective, manifest_sha256, file_count, files, pii_status, excluded_files}` | 404 `NOT_FOUND`, 422 `BRIEF_INVALID`, `BUDGET_MISMATCH` |
| GET | `/runs/{run_id}/pivots` | user | Pivot file metadata, `kpi_table_id`, the dimension pivot tables (creative, device, geography) and highlights | none | 200 `{items, kpi_table_id, pivots, highlights}` (empty before the pivot stage) | 404 |
| GET | `/runs/{run_id}/analysis` | user | The `optimization_analysis` row and the full analysis-to-date document | none | 200 `{summary, analysis_to_date}` | 404 (before the analysis stage) |
| GET | `/runs/{run_id}/trace` | user | Every provenance link of the run, oldest first | none | 200 `{run_id, items}` | 404 |
| GET | `/runs/{run_id}/memory` | user | Memory rows the run used (and the basis) and the row its approval added | none | 200 `{basis, used, added}` | 404 |
| GET | `/memory` | user | The historical optimization memory: seed rows plus rows from approvals in this environment | query `domain` (substring of domain or subdomain), `limit` | 200 `{count, items}` | 401 |

Optimization stages: `uploading`, `extracting_data`, `building_pivots`, `analysing`, `loading_context`, `calling_llm`,
`parsing_llm_output`, `validating`, `saved`. Model calls: `optimization_plan` (one repair retry) and
`optimization_chat`. `pii_status = files_excluded` on the folder upload means some CSV files were flagged by the PII
scan; the pipeline skips them. The upload `.csv` path through `POST /uploads` still exists for optimization use cases
but v1 runs started from it fail with `VALIDATION_FAILED` (see section 4.2).

## 7. Run resource (`GET /runs/{run_id}`)

| Field | Type | Meaning |
|---|---|---|
| `run_id`, `trace_id`, `use_case_id`, `service` | string | Identity |
| `status` | `queued` \| `running` \| `succeeded` \| `needs_review` \| `failed` | Run state |
| `stage` | string \| null | Last stage touched |
| `stages[]` | `{name, label, status: pending\|running\|done\|failed, started_at, finished_at, detail}` | Stage strip shown in the UI |
| `current_version` | int | Latest plan version (0 before the first save) |
| `approval_status` | `none` \| `approved` | Approval state |
| `error` | `{code, message}` \| null | Set when the run failed or needs review |
| `provider` | `{name, model, fallback}` | Provider that served the last model call |
| `params` | object | Optimization: `pivots`, `kpi_table_id`, `reference` (code-made context reused by chat). Strategy: `reference`, `ai_initial_split` |
| `created_at`, `updated_at` | string | Timestamps |

## 8. Audit actions written by the API

`login`, `login_failed`, `logout`, `environment_switched`, `user_created`, `upload_stored`, `pii_blocked`,
`campaign_folder_selected`, `feedback_recorded`, `run_started`, `optimization_context_loaded`, `plan_generated`,
`plan_regenerated` (optimization chat only), `chat_turn`, `run_needs_review`, `run_failed`, `plan_approved`,
`export_created`, `export_downloaded`, `memory_row_added`, `post_approval_failed`. Table: `audit_events`
(append-only).
