# 07 — Data Model and ERD (V1, as built)

Status: **Reference of the implemented database, derived from the migrations and the code on 2026-12-11.** Replaces the
earlier proposal text of this file (which described separate `platform`, `strategy` and `optimization` schemas and an
optimization daily-file design; neither exists in the code).

Sources of truth: `platform_svc/migrations/*.sql`, `strategy_svc/migrations/*.sql`, `optimization_svc/migrations/*.sql`,
migration runner `platform_svc/src/platform_svc/common/db.py`. Diagram: [erd_media_engine_v1.drawio](erd_media_engine_v1.drawio).
API that reads and writes these tables: [../api/09_api_contract.md](../api/09_api_contract.md). Field meanings of the
JSON documents: [data_dictionary_v1.md](data_dictionary_v1.md).

## 1. Database, dialect and migrations

| Item | Value |
|---|---|
| Cloud database | PostgreSQL database **`media_engine_v1`** (`deployment/db/create_database.ps1`, `deployment/infra/aws/data_stores.tf`, `deployment/infra/gcp/data_stores.tf`). Next version: `media_engine_v2` |
| Local database | SQLite file from `DATABASE_URL`, default `sqlite:///localOnly/control.db` (relative paths resolve against the repository root; the folder is git-ignored). The four local processes share the file (lock timeout 30 s) |
| Schema | One schema (the database default, `public` on PostgreSQL). Tables are named by owner prefix, not by schema |
| Access | SQLAlchemy Core with plain SQL (`common/db.py`: `fetch_all`, `fetch_one`, `execute`). No ORM |
| Dialect-neutral types | `TEXT`, `INTEGER`, `REAL`, `BOOLEAN`. JSON is stored as `TEXT` (columns named `*_json`). Timestamps are ISO-8601 UTC text with microseconds |
| Type mapping on PostgreSQL | `TEXT` → text, `INTEGER` → int4, `REAL` → float4 (single precision, about 6 to 7 significant digits), `BOOLEAN` → boolean |
| Migration runner | `migrate()` in `common/db.py`, called by `platform_svc.services.bootstrap.prepare()` when the platform process starts. Folder order: `platform_svc`, `strategy_svc`, `optimization_svc`; files sorted by name. Each file runs in its own transaction and is recorded in `schema_migrations` |
| Version names | Platform files keep their stem (`0001_v1`, `0002_platform_trace_v1`); service files are prefixed (`strategy_svc/0001_strategy_v1`, `optimization_svc/0001_optimization_v1`, `optimization_svc/0002_optimization_trace_v1`, `optimization_svc/0003_optimization_v1_memory`) |
| Statement splitting | Lines starting with `--` are dropped, then statements split on `;` at a line end. Comments must not contain `;` |

Large artefacts are not in the database. They live in the object store (`OBJECT_STORE_BASE_URI`: a local folder,
default `localOnly`, or `s3://bucket/prefix`) under `<environment_id>/<service>/<input|output>/<path>`, and tables keep
their URI (`local://...` or `s3://...`): uploaded files, plan versions (`<run_id>/plan_v<N>.json`), LLM prompts and
answers (`<run_id>/llm/<llm_call_id>_prompt.txt`, `_response.txt`), optimization frames, pivots and analysis, and the
approved Excel file (`<run_id>/final_plan_<run_id>.xlsx`).

## 2. Tables at a glance

| # | Table | Owner (migration) | Written by | Read by | Rows per | `environment_id` |
|---|---|---|---|---|---|---|
| 1 | `schema_migrations` | platform (`db.py`) | `db.migrate` | `db.migrate` | migration | no |
| 2 | `environments` | platform 0001 | `auth.seed` (from `ENVIRONMENTS_FILE`) | `auth` | client tenant | is the key |
| 3 | `users` | platform 0001 | `auth.seed`, `auth.create_user` | `auth`, `/admin/users` | user | nullable (global admin) |
| 4 | `sessions` | platform 0001 | `auth.login`, `switch_environment`, `logout` (delete) | `auth.principal_from_token` | sign-in | `active_environment_id` |
| 5 | `uploads` | platform 0001 | `POST /uploads`, `POST /campaign-folders/{id}/select` | `plan_runs.create_run`, both pipelines, `/admin/governance` | upload or folder selection | NOT NULL |
| 6 | `runs` | platform 0001 | `plan_runs` (create, stage and status updates, approval) | every run route, `/admin/analytics`, `/feedback` | run | NOT NULL |
| 7 | `plan_versions` | platform 0001 | `RunContext.save_version` | plan, versions, approval routes | plan version | NOT NULL |
| 8 | `chat_messages` | platform 0001 | `POST /runs/{id}/chat` | chat routes, optimization `on_approved` | message | NOT NULL |
| 9 | `reasoning_traces` | platform 0001 | `RunContext.save_version` (4 rows per version) | none in V1 (audit and export only) | layer of a version | NOT NULL |
| 10 | `llm_calls` | platform 0001 | `RunContext.record_llm` | `/admin/analytics`, `/admin/ai-ops` | model call | NOT NULL |
| 11 | `approvals` | platform 0001 | `POST /runs/{id}/approval` | `/admin/analytics`, `/admin/governance` | approval | NOT NULL |
| 12 | `feedback_ratings` | platform 0001 | `POST /feedback` | `/admin/analytics` | rating | NOT NULL |
| 13 | `audit_events` | platform 0001 | `audit.audit_event` (append-only) | `/admin/governance` | event | nullable (failed login) |
| 14 | `trace_links` | platform 0002 | `trace.add_link` (platform and services) | `GET /api/optimization/v1/runs/{id}/trace` | provenance link | NOT NULL |
| 15 | `strategy_brief_facts` | strategy 0001 | `strategy_svc.ingest.brief_reader.save_brief_facts` | `GET /api/strategy/v1/runs/{id}/brief-facts` | strategy run | NOT NULL |
| 16 | `optimization_run_summary` | optimization 0001 | **none** (legacy daily-file design) | none | — | NOT NULL |
| 17 | `optimization_inputs` | optimization 0002 | `POST /campaign-folders/{id}/select` | optimization pipeline | folder selection | NOT NULL |
| 18 | `optimization_input_files` | optimization 0002 | pipeline `persist_file` | none by API (trace target) | CSV file per run | NOT NULL |
| 19 | `optimization_kpi_tables` | optimization 0002 | pipeline `persist_pivots` | none by API (`kpi_table_id` in run params) | run | NOT NULL |
| 20 | `optimization_kpi_rows` | optimization 0002 | pipeline `persist_pivots` | none by API | KPI x dimension value | no (via `run_id`) |
| 21 | `optimization_metric_availability` | optimization 0002 | **none** (legacy campaign-folder KPI design) | none | — | no |
| 22 | `optimization_analysis` | optimization 0003 | pipeline `store_analysis` (delete then insert) | `GET /runs/{id}/analysis` | optimization run | NOT NULL |
| 23 | `optimization_memory` | optimization 0003 | `memory.ensure_seeded` (CSV seed), `memory.add_from_run` (on approval) | `memory.fetch_similar`, `GET /memory`, `GET /runs/{id}/memory` | memory row | nullable (NULL for seed rows) |

"Owner" is the service whose migration folder creates the table. All tables live in one database; platform code
(`plan_runs`, `trace`, `audit`) writes to platform tables on behalf of the strategy and optimization processes.

## 3. Entity-relationship diagram

Solid lines are foreign keys declared in the migrations. Soft references (no declared FK) are listed in section 5.

```mermaid
erDiagram
    environments ||--o{ users : "home environment"
    environments ||--o{ sessions : "active environment"
    users ||--o{ sessions : "signs in"
    environments ||--o{ uploads : scopes
    users ||--o{ uploads : "uploaded_by"
    uploads ||--o{ runs : "input of"
    users ||--o{ runs : "created_by"
    environments ||--o{ runs : scopes
    runs ||--o{ plan_versions : has
    runs ||--o{ chat_messages : has
    runs ||--o{ reasoning_traces : has
    runs |o--o{ llm_calls : "made (run_id nullable)"
    runs ||--o{ approvals : has
    users ||--o{ approvals : "approved_by"
    runs ||--o{ feedback_ratings : has
    users ||--o{ feedback_ratings : "created_by"
    users |o--o{ audit_events : "actor (nullable)"
    runs ||--o{ trace_links : has
    runs ||--o| strategy_brief_facts : "strategy facts"
    runs ||--o| optimization_run_summary : "legacy, unused"
    uploads ||--o{ optimization_inputs : "folder selection"
    users ||--o{ optimization_inputs : "selected_by"
    optimization_inputs ||--o{ optimization_input_files : contains
    runs ||--o{ optimization_input_files : "read in"
    optimization_inputs ||--o{ optimization_kpi_tables : "pivoted into"
    runs ||--o{ optimization_kpi_tables : has
    optimization_kpi_tables ||--o{ optimization_kpi_rows : has
    optimization_input_files |o--o{ optimization_kpi_rows : "source frame"
    optimization_kpi_tables ||--o{ optimization_metric_availability : "legacy, unused"
    runs ||--o| optimization_analysis : "analysis to date"
    optimization_inputs |o--o{ optimization_analysis : input

    environments {
        text environment_id PK
        text display_name
        text client_name
        text status
        text created_at
    }
    users {
        text user_id PK
        text username UK
        text password_hash
        text role "admin or end_user"
        text environment_id FK "NULL = global admin"
        boolean is_active
        text created_at
    }
    sessions {
        text token_hash PK "sha256 of token"
        text user_id FK
        text active_environment_id FK
        text expires_at
        text created_at
    }
    uploads {
        text upload_id PK
        text environment_id FK
        text use_case_id
        text service
        text filename
        integer size_bytes
        text sha256
        text storage_uri
        text pii_status
        text pii_findings
        text uploaded_by FK
        text created_at
    }
    runs {
        text run_id PK
        text environment_id FK
        text service
        text use_case_id
        text upload_id FK
        text trace_id
        text status
        text stage
        integer current_version
        text approval_status
        text error_code
        text error_message
        text provider_name
        text model
        boolean fallback
        text stages_json
        text params_json
        text export_uri
        text created_by FK
        text created_at
        text updated_at
    }
    plan_versions {
        text plan_version_id PK
        text run_id FK "UK with version"
        text environment_id FK
        integer version
        integer parent_version
        text change_request
        text plan_uri
        text plan_sha256
        boolean valid
        text validation_json
        text created_at
    }
    chat_messages {
        text message_id PK
        text run_id FK
        text environment_id FK
        text role "user or assistant"
        text content
        text layers_json
        integer plan_version
        boolean regenerated
        text created_by
        text created_at
    }
    reasoning_traces {
        text trace_row_id PK
        text run_id FK
        text environment_id FK
        integer plan_version
        text layer "observed analysed proposed justified"
        text payload_json
        text created_at
    }
    llm_calls {
        text llm_call_id PK
        text run_id FK "nullable"
        text environment_id FK
        text purpose
        text provider_name
        text model
        text prompt_version
        text prompt_sha256
        text prompt_uri
        text response_uri
        text status
        text error_code
        integer latency_ms
        integer input_chars
        integer output_chars
        boolean fallback
        text created_at
    }
    approvals {
        text approval_id PK
        text run_id FK
        text environment_id FK
        integer plan_version
        text decision "approved"
        text approved_by FK
        text plan_sha256
        text comment
        text approved_at
    }
    feedback_ratings {
        text feedback_id PK
        text run_id FK
        text environment_id FK
        integer rating "1 to 5"
        text reason_code
        text comment
        text created_by FK
        text created_at
    }
    audit_events {
        text event_id PK
        text environment_id "nullable, no FK"
        text actor_user_id FK "nullable"
        text action
        text entity_type
        text entity_id
        text request_id
        text detail_json
        text created_at
    }
    trace_links {
        text link_id PK
        text run_id FK
        text environment_id FK
        text source_type
        text source_id
        text relation
        text target_type
        text target_id
        text actor_user_id
        text created_at
    }
    strategy_brief_facts {
        text run_id PK,FK
        text environment_id FK
        text dataset_id
        text advertiser
        text market
        text currency
        text objective
        real total_budget
        integer io_count
        integer line_item_count
        text facts_json
        text created_at
    }
    optimization_run_summary {
        text run_id PK,FK
        text environment_id FK
        text analysis_start
        text analysis_end
        integer analysis_days
        integer horizon_days
        integer line_item_count
        text quadrant_counts_json
        real campaign_remaining
        integer tracking_break_count
        text created_at
    }
    optimization_inputs {
        text input_id PK
        text upload_id FK
        text environment_id FK
        text selected_by FK
        text campaign_folder_id
        text excluded_files_json
        text folder_name
        text folder_uri
        text brief_file_name
        text brief_sha256
        text objective
        text manifest_sha256
        integer file_count
        text created_at
    }
    optimization_input_files {
        text dataframe_id PK
        text input_id FK
        text run_id FK
        text environment_id FK
        text file_name
        text file_role
        text file_sha256
        integer size_bytes
        integer row_count
        integer column_count
        integer footer_rows_skipped
        text columns_json
        text frame_uri
        text created_at
    }
    optimization_kpi_tables {
        text kpi_table_id PK
        text run_id FK
        text input_id FK
        text environment_id FK
        text objective
        integer metric_count
        integer row_count
        text view_uri
        text created_at
    }
    optimization_kpi_rows {
        text kpi_row_id PK
        text kpi_table_id FK
        text run_id FK
        text metric_key
        text dataframe_id FK
        text dimension_key
        text dimension_value
        real numerator
        real denominator
        real metric_value
        integer row_count
        boolean is_default_all
        boolean in_llm_view
    }
    optimization_metric_availability {
        text availability_id PK
        text kpi_table_id FK
        text run_id FK
        text metric_key
        text dataframe_id FK
        text status
        text missing_fields_json
        boolean suggested_for_objective
    }
    optimization_analysis {
        text run_id PK,FK
        text environment_id FK
        text input_id FK
        text campaign_id
        text data_start
        text data_end
        integer flight_days
        integer days_elapsed
        integer days_remaining
        real total_budget
        real spend_to_date
        real expected_spend_to_date
        real pacing_pct
        real remaining_budget
        text code_signal
        integer line_item_count
        integer guardrail_failures
        text analysis_uri
        text created_at
    }
    optimization_memory {
        text memory_id PK
        text source "synthetic_seed or pipeline"
        text environment_id "soft ref"
        text run_id "soft ref"
        text approval_id "soft ref"
        integer plan_version
        text brand_name
        text domain
        text subdomain
        text channel
        integer checkpoint_day
        text kpi_snapshot_json
        text situation
        text action_taken
        text reasoning
        text verdict_level
        text created_at
    }
    schema_migrations {
        text version PK
        text applied_at
    }
```

`optimization_memory` shows its key columns only in the diagram; section 4.23 lists all 32 columns. Every FK to
`environments` from tables other than `users`, `sessions`, `uploads` and `runs` is left out of the diagram for
readability; each table's `environment_id` FK is listed in section 4.

## 4. Table specifications

Notation: **PK** primary key, **FK** foreign key (declared), **UK** unique, **NN** NOT NULL, `null` = nullable.
"Values" lists the values the code writes.

### 4.1 `schema_migrations` (platform, created by `db.migrate`)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| version | TEXT | NN | PK | `0001_v1`, `strategy_svc/0001_strategy_v1`, ... |
| applied_at | TEXT | NN | | When applied |

### 4.2 `environments` (platform 0001)

| Column | Type | Null | Key | Meaning / values |
|---|---|---|---|---|
| environment_id | TEXT | NN | PK | Tenant id: `nike`, `target` (from `platform_svc/config/environments.json`) |
| display_name | TEXT | NN | | Shown in the UI |
| client_name | TEXT | NN | | Client |
| status | TEXT | NN | | `active` (only active environments are listed or selectable) |
| created_at | TEXT | NN | | |

### 4.3 `users` (platform 0001)

| Column | Type | Null | Key | Meaning / values |
|---|---|---|---|---|
| user_id | TEXT | NN | PK | `usr_...` |
| username | TEXT | NN | UK | Lowercase `[a-z0-9._-]` for users made by API; seed users from `SEED_USERS_FILE` |
| password_hash | TEXT | NN | | `pbkdf2_sha256$<iterations>$<salt b64>$<digest b64>`. Seed passwords come from environment variables named in the seed file |
| role | TEXT | NN | CHECK in (`admin`, `end_user`) | |
| environment_id | TEXT | null | FK → environments | Home environment; NULL = global admin |
| is_active | BOOLEAN | NN | | Inactive users cannot sign in (no API sets it to false in V1) |
| created_at | TEXT | NN | | |

### 4.4 `sessions` (platform 0001)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| token_hash | TEXT | NN | PK | SHA-256 hex of the bearer token (the token itself is never stored) |
| user_id | TEXT | NN | FK → users | |
| active_environment_id | TEXT | NN | FK → environments | Scope of every request made with this token |
| expires_at | TEXT | NN | | `created_at + SESSION_TTL_HOURS` |
| created_at | TEXT | NN | | |

### 4.5 `uploads` (platform 0001) — index `ix_uploads_env_sha (environment_id, sha256)`

| Column | Type | Null | Key | Meaning / values |
|---|---|---|---|---|
| upload_id | TEXT | NN | PK | `upl_...` |
| environment_id | TEXT | NN | FK → environments | |
| use_case_id | TEXT | NN | | Id from `demo_use_cases.json` (no FK; config) |
| service | TEXT | NN | | `strategy` or `optimization` |
| filename | TEXT | NN | | Safe file name; for a campaign folder, the folder name |
| size_bytes | INTEGER | NN | | File size; for a folder, the sum of its files |
| sha256 | TEXT | NN | | File hash; for a folder, the manifest hash (sha256 over `name:sha256` lines) |
| storage_uri | TEXT | NN | | `local://...` or `s3://...`; empty string when PII-blocked; for a campaign folder, the absolute server folder path |
| pii_status | TEXT | NN | | `clean`, `blocked` (file not stored), `files_excluded` (folder: some CSVs flagged and skipped) |
| pii_findings | TEXT (JSON) | null | | Upload: list of findings; folder: `{file_name: [findings]}` |
| uploaded_by | TEXT | NN | FK → users | |
| created_at | TEXT | NN | | |

### 4.6 `runs` (platform 0001) — index `ix_runs_env_created (environment_id, created_at)`

| Column | Type | Null | Key | Meaning / values |
|---|---|---|---|---|
| run_id | TEXT | NN | PK | `run_...` |
| environment_id | TEXT | NN | FK → environments | |
| service | TEXT | NN | | `strategy`, `optimization` |
| use_case_id | TEXT | NN | | Config id |
| upload_id | TEXT | NN | FK → uploads | Input |
| trace_id | TEXT | NN | | `trc_...`, returned to the caller |
| status | TEXT | NN | | `queued`, `running`, `succeeded`, `needs_review`, `failed` |
| stage | TEXT | null | | Last stage name |
| current_version | INTEGER | NN | | 0 until the first plan version |
| approval_status | TEXT | NN | | `none`, `approved` |
| error_code, error_message | TEXT | null | | Outcome code (see API contract section 4.2) |
| provider_name, model | TEXT | null | | Provider of the last model call |
| fallback | BOOLEAN | NN | | Last call served by the fallback provider |
| stages_json | TEXT (JSON) | NN | | `[{name, label, status, started_at, finished_at, detail}]` |
| params_json | TEXT (JSON) | null | | Strategy: `reference`, `ai_initial_split`. Optimization: `pivots`, `kpi_table_id`, `reference` (campaign, analysis, pivots, highlights, memory, playbook, source files, dataset, brief IOs, lines, guardrails) |
| export_uri | TEXT | null | | Approved Excel file URI |
| created_by | TEXT | NN | FK → users | |
| created_at, updated_at | TEXT | NN | | |

### 4.7 `plan_versions` (platform 0001) — UNIQUE `(run_id, version)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| plan_version_id | TEXT | NN | PK | `pv_...` |
| run_id | TEXT | NN | FK → runs | |
| environment_id | TEXT | NN | FK → environments | |
| version | INTEGER | NN | UK with run_id | 1, 2, ... |
| parent_version | INTEGER | null | | Version the chat change started from |
| change_request | TEXT | null | | First 200 characters of the chat message that produced it |
| plan_uri | TEXT | NN | | Object store URI of `plan_v<N>.json` (the plan document) |
| plan_sha256 | TEXT | NN | | Hash of the stored JSON bytes; copied to `approvals.plan_sha256` |
| valid | BOOLEAN | NN | | Passed the blocking code checks |
| validation_json | TEXT (JSON) | null | | `{schema_valid, budget_check, grounding_check, warnings}` |
| created_at | TEXT | NN | | |

### 4.8 `chat_messages` (platform 0001)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| message_id | TEXT | NN | PK | `msg_...` |
| run_id | TEXT | NN | FK → runs | |
| environment_id | TEXT | NN | FK → environments | |
| role | TEXT | NN | CHECK in (`user`, `assistant`) | |
| content | TEXT | NN | | Message or reply text |
| layers_json | TEXT (JSON) | null | | Assistant: `{observed[], analysed[], proposed[], justified[]}`; user: NULL |
| plan_version | INTEGER | null | | User: version current when asked; assistant: version after the turn |
| regenerated | BOOLEAN | NN | | Assistant turn created a new plan version |
| created_by | TEXT | NN | | user_id of the planner (also on assistant rows; no FK) |
| created_at | TEXT | NN | | Microsecond order is the chat order |

### 4.9 `reasoning_traces` (platform 0001)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| trace_row_id | TEXT | NN | PK | `trc_...` |
| run_id | TEXT | NN | FK → runs | |
| environment_id | TEXT | NN | FK → environments | |
| plan_version | INTEGER | null | | Version the layer belongs to |
| layer | TEXT | NN | CHECK in (`observed`, `analysed`, `proposed`, `justified`) | Four-layer rule: four rows per version |
| payload_json | TEXT (JSON) | NN | | Copy of `plan.layers.<layer>` |
| created_at | TEXT | NN | | |

### 4.10 `llm_calls` (platform 0001) — index `ix_llm_env_created (environment_id, created_at)`

| Column | Type | Null | Key | Meaning / values |
|---|---|---|---|---|
| llm_call_id | TEXT | NN | PK | `llm_...` |
| run_id | TEXT | null | FK → runs | |
| environment_id | TEXT | NN | FK → environments | |
| purpose | TEXT | NN | | `strategy_plan`, `strategy_line_items`, `strategy_chat`, `optimization_plan`, `optimization_chat` |
| provider_name | TEXT | NN | | `mock`, `openrouter`, `dentsu_gpt`, `bedrock`, `gcp_vertex`, `none` |
| model | TEXT | NN | | Served model name |
| prompt_version | TEXT | NN | | `strategy.v2`, `optimization.v3` (before D-097), `optimization.v4` |
| prompt_sha256 | TEXT | NN | | sha256 of `system + "\n---\n" + user` |
| prompt_uri, response_uri | TEXT | null | | Object store copies (never logged) |
| status | TEXT | NN | | `ok`, `fallback`, `error` |
| error_code | TEXT | null | | `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED` |
| latency_ms, input_chars, output_chars | INTEGER | NN | | Metrics |
| fallback | BOOLEAN | NN | | Served by `LLM_FALLBACK_PROVIDER` |
| created_at | TEXT | NN | | |

### 4.11 `approvals` (platform 0001)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| approval_id | TEXT | NN | PK | `apr_...` |
| run_id | TEXT | NN | FK → runs | One per run (enforced by code, not by a constraint) |
| environment_id | TEXT | NN | FK → environments | |
| plan_version | INTEGER | NN | | Approved version (must equal `runs.current_version`) |
| decision | TEXT | NN | CHECK in (`approved`) | |
| approved_by | TEXT | NN | FK → users | |
| plan_sha256 | TEXT | NN | | Hash of the approved plan JSON |
| comment | TEXT | null | | Up to 500 characters |
| approved_at | TEXT | NN | | |

### 4.12 `feedback_ratings` (platform 0001)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| feedback_id | TEXT | NN | PK | `fbk_...` |
| run_id | TEXT | NN | FK → runs | |
| environment_id | TEXT | NN | FK → environments | |
| rating | INTEGER | NN | CHECK 1..5 | |
| reason_code | TEXT | null | | Free code, up to 60 characters |
| comment | TEXT | null | | Up to 1000 characters |
| created_by | TEXT | NN | FK → users | |
| created_at | TEXT | NN | | |

### 4.13 `audit_events` (platform 0001) — index `ix_audit_env_created (environment_id, created_at)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| event_id | TEXT | NN | PK | `aud_...` |
| environment_id | TEXT | null | (no FK) | NULL for `login_failed` |
| actor_user_id | TEXT | null | FK → users | |
| action | TEXT | NN | | See API contract section 8 |
| entity_type | TEXT | NN | | `user`, `upload`, `run`, `approval`, `environment`, `optimization_memory` |
| entity_id | TEXT | null | | Id of the entity (username for `login_failed`) |
| request_id | TEXT | null | | Request id of the HTTP call |
| detail_json | TEXT (JSON) | null | | Small detail object (never prompts or file contents) |
| created_at | TEXT | NN | | |

### 4.14 `trace_links` (platform 0002) — indexes `ix_trace_run_created (run_id, created_at)`, `ix_trace_source (source_type, source_id)`, `ix_trace_target (target_type, target_id)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| link_id | TEXT | NN | PK | `lnk_...` |
| run_id | TEXT | NN | FK → runs | |
| environment_id | TEXT | NN | FK → environments | |
| source_type, source_id | TEXT | NN | | Polymorphic reference (no FK) |
| relation | TEXT | NN | | See data dictionary section 6 |
| target_type, target_id | TEXT | NN | | Polymorphic reference (no FK) |
| actor_user_id | TEXT | null | (no FK) | User whose request made the link |
| created_at | TEXT | NN | | |

### 4.15 `strategy_brief_facts` (strategy 0001)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| run_id | TEXT | NN | PK, FK → runs | One row per strategy run (delete then insert on retry) |
| environment_id | TEXT | NN | FK → environments | |
| dataset_id | TEXT | null | | Always NULL in V1 |
| advertiser, market, currency, objective | TEXT | NN | | From the brief profile (empty string when not found) |
| total_budget | REAL | NN | | Total budget read by code (0 when not found) |
| io_count | INTEGER | NN | | Insertion orders in the matrix (channels x stages, 9) |
| line_item_count | INTEGER | NN | | `io_count x STRATEGY_LINES_PER_IO` (18) |
| facts_json | TEXT (JSON) | NN | | `{profile, sheets}` |
| created_at | TEXT | NN | | |

### 4.16 `optimization_run_summary` (optimization 0001) — not written in V1

| Column | Type | Null | Key |
|---|---|---|---|
| run_id | TEXT | NN | PK, FK → runs |
| environment_id | TEXT | NN | FK → environments |
| analysis_start, analysis_end | TEXT | NN | |
| analysis_days, horizon_days, line_item_count, tracking_break_count | INTEGER | NN | |
| quadrant_counts_json | TEXT | NN | |
| campaign_remaining | REAL | NN | |
| created_at | TEXT | NN | |

Left from the replaced daily-file design. No code writes or reads it; optimization v1 uses `optimization_analysis`.

### 4.17 `optimization_inputs` (optimization 0002) — index `ix_opt_inputs_upload (upload_id)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| input_id | TEXT | NN | PK | `inp_...` |
| upload_id | TEXT | NN | FK → uploads | The upload row made by the same selection |
| environment_id | TEXT | NN | FK → environments | |
| selected_by | TEXT | NN | FK → users | |
| campaign_folder_id | TEXT | NN | | `DS01`, ... (folder name prefix) |
| excluded_files_json | TEXT (JSON) | NN | | CSV files flagged by the PII scan; the pipeline skips them |
| folder_name | TEXT | NN | | |
| folder_uri | TEXT | NN | | Absolute server path of the folder |
| brief_file_name, brief_sha256 | TEXT | NN | | The `*Media_Brief*.xlsx` file and its hash |
| objective | TEXT | null | | From the brief |
| manifest_sha256 | TEXT | NN | | Same as `uploads.sha256` |
| file_count | INTEGER | NN | | CSVs plus the brief |
| created_at | TEXT | NN | | |

### 4.18 `optimization_input_files` (optimization 0002) — index `ix_opt_files_run (run_id)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| dataframe_id | TEXT | NN | PK | `dfr_...` |
| input_id | TEXT | NN | FK → optimization_inputs | |
| run_id | TEXT | NN | FK → runs | |
| environment_id | TEXT | NN | FK → environments | |
| file_name | TEXT | NN | | |
| file_role | TEXT | NN | | `sdf_insertion_orders`, `sdf_line_items`, `creative`, `device`, `geography` |
| file_sha256, size_bytes | TEXT, INTEGER | NN | | |
| row_count, column_count | INTEGER | NN | | After footer and total rows are removed |
| footer_rows_skipped | INTEGER | NN | | DV360 report footer lines and non-date rows dropped |
| columns_json | TEXT (JSON) | NN | | Column names |
| frame_uri | TEXT | null | | `input_frames/<dataframe_id>.csv` in the run output |
| created_at | TEXT | NN | | |

### 4.19 `optimization_kpi_tables` (optimization 0002) — index `ix_opt_kpi_tables_run (run_id)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| kpi_table_id | TEXT | NN | PK | `kpt_...`; one per run (the pivot set) |
| run_id | TEXT | NN | FK → runs | |
| input_id | TEXT | NN | FK → optimization_inputs | |
| environment_id | TEXT | NN | FK → environments | |
| objective | TEXT | null | | Campaign objective |
| metric_count | INTEGER | NN | | Distinct KPI keys across the pivots |
| row_count | INTEGER | NN | | Rows written to `optimization_kpi_rows` |
| view_uri | TEXT | null | | `pivots/pivots.json` in the run output |
| created_at | TEXT | NN | | |

### 4.20 `optimization_kpi_rows` (optimization 0002) — index `ix_opt_kpi_rows_table (kpi_table_id, metric_key)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| kpi_row_id | TEXT | NN | PK | `kpr_...` |
| kpi_table_id | TEXT | NN | FK → optimization_kpi_tables | |
| run_id | TEXT | NN | FK → runs | |
| metric_key | TEXT | NN | | KPI key from `pivot_kpis_v1.json` (`spend`, `cpm`, `vcr`, ...) |
| dataframe_id | TEXT | null | FK → optimization_input_files | Source dimension file |
| dimension_key | TEXT | NN | | `creative`, `device`, `geography` |
| dimension_value | TEXT | NN | | Pivot value (`" \| "`-joined keys) or `ALL` for the file total |
| numerator, denominator | REAL | null | | Always NULL in V1 |
| metric_value | REAL | null | | KPI value (NULL when the denominator is 0) |
| row_count | INTEGER | NN | | Source rows in the group (0 for `ALL`) |
| is_default_all | BOOLEAN | NN | | Row is the file total |
| in_llm_view | BOOLEAN | NN | | Always true in V1 |

### 4.21 `optimization_metric_availability` (optimization 0002) — index `ix_opt_avail_table (kpi_table_id)`; not written in V1

| Column | Type | Null | Key |
|---|---|---|---|
| availability_id | TEXT | NN | PK |
| kpi_table_id | TEXT | NN | FK → optimization_kpi_tables |
| run_id | TEXT | NN | FK → runs |
| metric_key | TEXT | NN | |
| dataframe_id | TEXT | null | FK → optimization_input_files |
| status | TEXT | NN | |
| missing_fields_json | TEXT | null | |
| suggested_for_objective | BOOLEAN | NN | |

Unavailable KPIs per dimension are now carried in the plan document (`dimension_pivots.<dim>.unavailable_kpis`).

### 4.22 `optimization_analysis` (optimization 0003)

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| run_id | TEXT | NN | PK, FK → runs | One row per optimization run (delete then insert) |
| environment_id | TEXT | NN | FK → environments | |
| input_id | TEXT | null | FK → optimization_inputs | |
| campaign_id | TEXT | null | | From the brief |
| data_start, data_end | TEXT | NN | | First and last date in the line item source file |
| flight_days, days_elapsed, days_remaining | INTEGER | NN | | Days elapsed = data end − flight start + 1 (capped) |
| total_budget | REAL | NN | | Brief total budget |
| spend_to_date | REAL | NN | | Sum of line item spend to date |
| expected_spend_to_date | REAL | NN | | `budget x days_elapsed / flight_days` |
| pacing_pct | REAL | null | | `spend / expected x 100` |
| remaining_budget | REAL | NN | | `max(budget − spend, 0)` |
| code_signal | TEXT | NN | | `very_necessary`, `can_optimize`, `no_need` |
| line_item_count | INTEGER | NN | | |
| guardrail_failures | INTEGER | NN | | Guardrails with status `fail` |
| analysis_uri | TEXT | null | | `analysis_to_date.json` in the run output |
| created_at | TEXT | NN | | |

### 4.23 `optimization_memory` (optimization 0003) — indexes `ix_opt_memory_domain (domain, subdomain)`, `ix_opt_memory_run (run_id)`

| Column | Type | Null | Key | Meaning |
|---|---|---|---|---|
| memory_id | TEXT | NN | PK | `OM-SEED-nnn` (seed) or `om_...` (approval) |
| source | TEXT | NN | | `synthetic_seed` or `pipeline` |
| environment_id | TEXT | null | soft ref | NULL for seed rows (shared); environment of the approval otherwise |
| run_id, approval_id | TEXT | null | soft ref | Run and approval that added the row |
| plan_version | INTEGER | null | | Approved version |
| brand_name | TEXT | NN | | Pipeline rows: campaign advertiser |
| company_name | TEXT | null | | |
| domain | TEXT | NN | | Vertical (`unknown` when the brief has none) |
| subdomain, market, objective | TEXT | null | | |
| channel | TEXT | NN | | `programmatic` |
| campaign_name | TEXT | null | | |
| period_start, period_end | TEXT | null | | Flight dates |
| flight_days, checkpoint_day | INTEGER | null | | Checkpoint day = days elapsed at the analysis |
| checkpoint_label | TEXT | null | | `day N of M` |
| total_budget, spend_to_date, pacing_pct | REAL | null | | Campaign numbers at the checkpoint |
| currency | TEXT | null | | |
| kpi_snapshot_json | TEXT (JSON) | NN | | Per line item KPI, target, actual, index, pacing, type |
| situation | TEXT | NN | | What was seen (up to 4000 characters) |
| action_taken | TEXT | NN | | Verdict headline and budget moves (up to 4000) |
| reasoning | TEXT | NN | | Reasoning lines joined (up to 6000) |
| outcome | TEXT | null | | Seed rows only; NULL for pipeline rows until filled |
| planner_notes | TEXT | null | | Planner chat messages and approval comment joined with ` \| ` |
| verdict_level | TEXT | NN | | `very_necessary`, `can_optimize`, `no_need` |
| approved_by | TEXT | null | | Username of the approver (not a user_id) |
| created_at | TEXT | NN | | |

Seeded once from `OPTIMIZATION_MEMORY_SEED_FILE` (default `optimization_svc/data/optimization_memory_seed_v1.csv`,
50 synthetic rows) the first time the table has no seed row.

## 5. Soft references (no declared foreign key)

| Column | Points to | Note |
|---|---|---|
| `runs.use_case_id`, `uploads.use_case_id` | `demo_use_cases.json` | Configuration, not a table |
| `chat_messages.plan_version`, `reasoning_traces.plan_version`, `approvals.plan_version` | `plan_versions (run_id, version)` | Join on run and version |
| `chat_messages.created_by`, `trace_links.actor_user_id` | `users.user_id` | |
| `audit_events.environment_id` | `environments` | Nullable for failed logins |
| `trace_links.source_*`, `target_*` | Any table by type | Polymorphic |
| `optimization_memory.environment_id`, `run_id`, `approval_id` | `environments`, `runs`, `approvals` | No FK so seed rows can exist without them |
| `optimization_memory.approved_by` | `users.username` | |
| `optimization_inputs.folder_uri`, `uploads.storage_uri` | Server folder or object store | |

## 6. Tenant isolation (`environment_id`)

- Every business table carries `environment_id` (NOT NULL) except: `users` (NULL = global admin), `audit_events`
  (NULL for failed logins), `optimization_memory` (NULL for shared seed rows), and the child tables
  `optimization_kpi_rows` and `optimization_metric_availability`, which have no `environment_id` and are scoped through
  `run_id` / `kpi_table_id`.
- Isolation is enforced in the application: every query filters on the session's `active_environment_id`. The database
  has no row-level security.
- The object store key starts with the environment id, so files are separated the same way.

## 7. Retention and deletion

| Data | What the code does |
|---|---|
| All business tables | No delete or purge job in V1. Rows are kept indefinitely |
| `sessions` | Deleted on logout. Expired sessions are rejected but never deleted |
| `strategy_brief_facts`, `optimization_analysis` | Delete-then-insert of the run's own row when the stage runs again |
| `audit_events` | Append-only by design (`services/audit.py` never updates or deletes) |
| Object store files | Never deleted by the code |
| Blocked uploads | The file is not stored; the `uploads` row and the audit event are kept as evidence |

Retention periods and purge rules are open governance items (see `doc/governance/12_compliance_privacy_security.md`).
