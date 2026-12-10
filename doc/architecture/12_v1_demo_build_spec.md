# 12 — V1 Demo Build Spec (Strategy, Optimization, Admin)

Status: **Proposal under Gate A waiver D-028.** Owner instructions: I-38 to I-47 (`doc/00_project_instructions_log.md`, section H). Diagrams: `doc/flowDetails/strategy_run_flow.drawio` and `doc/flowDetails/optimization_run_flow.drawio`. Plan contract: `doc/data/plan_json_contract_v1.md` and `platform_svc/schemas/plan_schema_v1.json`.

This document is the V1 contract. Code follows it. A change to behaviour, API, data or config updates this file first (D-028 section "change control" in `02_development_philosophy_and_phases.md`).

---

## 1. Scope

**In V1**

- Front end with three areas: **Strategy** tab, **Optimization** tab, **Admin** tab (admins only).
- **Strategy**: upload a client media brief (Excel). Engine extracts the brief, asks the LLM for a plan, shows the plan, runs review and approval (HITL) chat, and on approval produces a final Excel plan for download.
- **Optimization**: choose a campaign folder on the server (the media brief and every CSV file of the campaign; D-052). Engine builds pivot tables in the background, computes pacing, KPI index and quadrant in code, asks the LLM for the next-window strategy, runs HITL chat, and on approval produces a final Excel plan for download.
- Two demo use cases from the CH031 pack: **DS01** (Northwind Snacks, US, awareness) and **DS02** (Lumora Skincare, UK, conversion). The framework reads use cases from config, so more can be added without code.
- Two demo environments, **Nike** and **Target**, with isolated data. A platform admin switches between them.
- Local-only folder for test and demo. Cloud mode (S3 + PostgreSQL) selected by environment variables. Same code path for both.
- Simple username and password auth, stored in a `users` table, roles `end_user` and `admin`.
- Four-layer output (observed, analysed, proposed, justified) on every AI output, every version and every chat reply.
- Audit events, LLM call log, PII scan on upload, approval record, feedback rating.

**Not in V1** (moved to V2, see `governance/16_suggested_additions.md`)

- Live connectors and any write-back to ad platforms (`FEATURE_WRITEBACK=false`, hard rule).
- Optimization input is the campaign folder (D-052): every CSV is read, and the KPI engine uses all of them. Browser upload of a folder is V2.
- Learning DB and memory of historical runs (D-022).
- SSO, MFA, fine-grained RBAC, row-level security in a shared database.
- Quadrant time evolution, scenario feedback sets, answer-key harness UI.

---

## 2. Containers and code layout

Four service folders, one runtime process for the demo (D-029). Each folder keeps its own boundary so it can become its own container later.

```
frontend_svc/                 React + Vite UI (Strategy, Optimization, Admin tabs)
  src/                        app shell, panels, API client
platform_svc/                 shared library and API entry point
  schemas/                    plan_schema_v1.json, chat_response_schema_v1.json
  config/                     environments.json, seed_users.json, demo_use_cases.json
  src/platform_svc/           settings, db, storage, auth, audit, pii, llm/, plan_contract,
                              plan_export, plan_runs (generic run engine), brief (shared brief parser), usecases, routes_platform, main
strategy_svc/
  config/channel_mix_priors.json
  prompts/                    strategy_plan.md, strategy_chat.md   (prompt_version strategy.v1)
  src/strategy_svc/           pipeline (plan and chat), mock (offline responder), excel, routes
optimization_svc/
  prompts/                    optimization_plan.md, optimization_chat.md (prompt_version optimization.v2)
  src/optimization_svc/       daily (parser and pivots), analysis, mock (offline responder), pipeline (plan and chat), excel, routes
localOnly/                    runtime data (git-ignored): see section 3
scripts/                      run_backend.ps1, run_frontend.ps1, smoke_test.py
tests/                        pytest: parsers, analysis, schema, end-to-end (mock LLM)
```

**Import rule.** `strategy_svc` and `optimization_svc` import from `platform_svc` only. Neither imports the other. `platform_svc` never imports a service.

**Entry point.** `platform_svc.main:app` (FastAPI). It mounts `/api/platform/v1`, `/api/strategy/v1` and `/api/optimization/v1`.

**Run locally.** `scripts/run_backend.ps1` (port 8000) and `scripts/run_frontend.ps1` (port 5173, proxies `/api` to 8000).

---

## 3. Storage

### 3.1 Files (object store)

`OBJECT_STORE_BASE_URI` selects the store. A local path means the folder store. An `s3://bucket/prefix` URI means S3. One variable, no mode switch.

| Base URI | Where | Key layout |
|---|---|---|
| local path (default `localOnly`) | the folder | `<base>/<environment_id>/<service>/<input or output>/<...>` |
| `s3://<bucket>/<prefix>` | the S3 bucket (`OBJECT_STORE_ENDPOINT` optional, for MinIO) | `s3://<bucket>/<prefix>/<environment_id>/<service>/<input or output>/<...>` |

Folder layout for the local-only folder (created at run time):

```
localOnly/
  nike/
    strategy/input/<upload_id>/<original filename>
    strategy/output/<run_id>/plan_v<n>.json
    strategy/output/<run_id>/prompt_<llm_call_id>.txt
    strategy/output/<run_id>/raw_llm_<llm_call_id>.txt
    strategy/output/<run_id>/final_plan_<run_id>.xlsx
    optimization/input/<upload_id>/<original filename>
    optimization/output/<run_id>/pivot_line_item.csv
    optimization/output/<run_id>/pivot_day.csv
    optimization/output/<run_id>/pivot_channel.csv
    optimization/output/<run_id>/plan_v<n>.json
    optimization/output/<run_id>/final_plan_<run_id>.xlsx
  target/ ...                   same layout
  control.db                    (only when DATABASE_URL is the default SQLite file, see 3.2)
```

Rules.

- Uploads never leave the environment folder. A file in `_answer_key/` is rejected at upload (the product never reads answer keys).
- `input/` is written once. `output/` is written by the run engine only.
- Object keys are generated by the server (`upload_id`, `run_id`). The user's filename is kept only as metadata and as the download name, after sanitising.

### 3.2 Records (database)

`DATABASE_URL` selects the database. The same SQLAlchemy Core code works for both.

| Mode | Example | Use |
|---|---|---|
| SQLite | `sqlite:///localOnly/control.db` | local and tests |
| PostgreSQL | `postgresql+psycopg://user:***@host:5432/media_engine_v1` | cloud (per environment stack, D-030) |

Tables are in section 12. Access is through SQLAlchemy Core, so one code path runs on SQLite and PostgreSQL. Migrations are plain SQL files `platform_svc/migrations/NNNN_<name>.sql`, written in dialect-neutral types (TEXT, INTEGER, BOOLEAN, REAL). JSON is stored as TEXT. Timestamps are ISO-8601 TEXT in UTC. Files are applied in filename order and recorded in `schema_migrations` (the usual numbered-migration convention). Every tenant table has `environment_id`. Every query filters on it. The active environment comes from the session (section 5), never from the request body.

---

## 4. Front end (`frontend_svc`)

### 4.1 Shell

- **Top bar**: product name, environment switcher (admins only: list of environments from `GET /api/platform/v1/environments`), user name and role, logout.
- **Banner** (always visible): "Synthetic demo data · AI proposes only · nothing is sent to an ad platform".
- **Tabs**: `Strategy` | `Optimization` | `Admin` (Admin only for role `admin`). End users see the first two.

### 4.2 Use-case workspace (used by Strategy and Optimization)

Two columns, each 50% of the width. The left column is split vertically.

```
+--------------------------------------+--------------------------------------+
| A. Upload (top 20-30% of left)       | D. HITL panel (right column)         |
|  - use case dropdown (from config)   |  header: "Review and approval"       |
|  - file picker (.xlsx or .csv)       |  button top-right: [Approve strategy]|
|  - [Upload and run]                  |     (label "Approve optimization"    |
+--------------------------------------+      on Optimization tab)             |
| B. Stages (strip under upload)       |  chat thread (user / assistant)      |
|  uploading > extracting > calling    |  each assistant reply shows its      |
|  LLM > parsing output > validating   |  four-layer tabs and a "New plan     |
|  > saved                             |  version" tag when regenerated       |
+--------------------------------------+  input box + [Send]                  |
| C. AI output (rest of left column,   |                                      |
|    scrollable, padded)               |  After approval: [Download Excel]    |
|  - version selector (v1, v2 ...)     |  and a feedback rating (1 to 5)      |
|  - budget bar, channel split table   |                                      |
|  - insertion orders and line items   |                                      |
|  - guardrails with pass or fail      |                                      |
|  - optimization: diagnosis table,    |                                      |
|    actions, next-window plan         |                                      |
|  - four-layer accordion (observed,   |                                      |
|    analysed, proposed, justified)    |                                      |
|  - projections, labelled separately  |                                      |
+--------------------------------------+--------------------------------------+
```

Behaviour.

1. **Upload and run** posts the file to `POST /api/platform/v1/uploads`, then starts the run with `POST /api/<svc>/v1/runs`. The stage strip polls `GET /api/<svc>/v1/runs/{run_id}` every 1 second until the run is `succeeded`, `needs_review` or `failed`.
2. **Stages** come from the run's `stages[]` list (section 7). A failed stage shows the error code and message.
3. **AI output** loads `GET /api/<svc>/v1/runs/{run_id}/plan` (latest version, or `?version=n`). A `needs_review` run shows the validation warnings and the raw LLM text reference, and no approve button.
4. **Chat** sends `POST /api/<svc>/v1/runs/{run_id}/chat`. The reply is shown on the right. If `plan_version` changed, the output panel reloads and shows the new version.
5. **Approve strategy** opens a modal (section 4.3). It calls `POST .../approval/preview` to fill the highlights.
6. **Download** appears after approval and calls `GET .../export`.

Disabled states. Upload is disabled while a run is active. Chat is disabled while a run is active (`409 STATE_CONFLICT`). Approve is disabled when there is no valid latest plan.

### 4.3 Approval modal

- Title: "Approve this strategy?" (or "optimization").
- Body: plan version, budget total and allocated, channel split (three numbers), up to five highlights from `layers.proposed.highlights`, and the count of open warnings.
- Buttons: **Approve** (calls `POST .../approval` with `plan_version`) and **Let me review once again** (closes the modal, no API call).
- On success: modal closes, the top-right button changes to "Approved", and the **Download Excel** button appears in the HITL panel.

### 4.4 Admin tab (admin role)

Sub-tabs.

- **Analytics**: runs by status and use case, approvals, feedback average, per environment.
- **AI Ops**: LLM calls (provider, model, latency, status, error code, fallback flag), error counts by code, fallback count.
- **Governance**: audit events (latest 200), uploads with PII scan result, approvals with approver and plan version, users with role and environment.
- **Users**: list users; create user (username, role, environment, password set by the admin); activate or deactivate.

### 4.5 Visual rules

Dentsu design tokens where available; plain CSS otherwise. Numbers are right-aligned. Every number shows its layer badge (`observed`, `analysed`, `projected`). Projected numbers use a dashed border.

---

## 5. Environments and tenancy

### 5.1 Registry

`platform_svc/config/environments.json` (not secret):

```json
[
  { "environment_id": "nike",   "display_name": "Nike",   "client_name": "Nike",   "status": "active" },
  { "environment_id": "target", "display_name": "Target", "client_name": "Target", "status": "active" }
]
```

Seeded into `environments` at start-up. A new client adds one row and one stack in the cloud (D-030).

### 5.2 Resolution

1. Login returns a bearer token. The session row stores `active_environment_id` (the user's own environment for end users; the first active environment for admins).
2. `POST /api/platform/v1/session/environment` (admin only) changes `active_environment_id`. An end user calling it gets `403 FORBIDDEN`.
3. Every request handler reads the environment from the session and passes it to storage (`<env>/...`) and to queries (`WHERE environment_id = :env`).
4. An end user can never read another environment's rows. The check is in the session loader, not in each route.

### 5.3 Isolation statement (what V1 does and does not claim)

- Demo: logical isolation in one database (`environment_id` on every row) and physical isolation of files (one folder per environment).
- Cloud: one stack per client environment (own database, own bucket, own secrets). The admin switcher then selects the stack's base URL from the registry.

---

## 6. Use cases (config, not code)

`platform_svc/config/demo_use_cases.json`:

```json
{
  "use_cases": [
    {
      "use_case_id": "strategy_ds01_northwind_us_awareness",
      "service": "strategy",
      "label": "Strategy: Northwind Snacks US awareness (DS01)",
      "dataset_id": "DS01",
      "accepts": [".xlsx"],
      "reference_brief": null,
      "enabled_environments": ["nike", "target"]
    },
    {
      "use_case_id": "optimization_ds01_northwind_us_awareness",
      "service": "optimization",
      "label": "Optimization: Northwind Snacks US awareness (DS01)",
      "dataset_id": "DS01",
      "accepts": [".csv"],
      "reference_brief": "${DEMO_DATA_ROOT}/DS01_NorthwindSnacks_US_Awareness/00_Media_Brief_IO.xlsx",
      "analysis_window_days": 15,
      "horizon_days": 15,
      "enabled_environments": ["nike", "target"]
    }
  ]
}
```

Plus the two DS02 entries (UK conversion, `GBP`, KPI `CPA`). Adding a dataset is a config change.

The media brief in the campaign folder is the signed IO workbook (`reference_brief` in the use-case config is not read for optimization any more; D-052). It supplies campaign budget, IO and line-item budgets, KPI targets and guardrails for optimization. The daily file carries none of these, so V1 reads them from the reference brief. This is assumption A-OPT-01 and question Q-053.

`DEMO_DATA_ROOT` is an environment variable. Its default is the CH031 pack folder under `doc/data/`. The pack may move out of `doc/` (open item from the handoff). The `_answer_key` folder is never read.

---

## 7. Use-case pipelines

Both pipelines use the same run engine (`platform_svc.plan_runs`). Each run has an ordered list of stages. A stage has `name`, `status` (`pending`, `running`, `done`, `failed`, `skipped`), `started_at`, `finished_at` and `detail`.

### 7.1 Strategy pipeline (`strategy_svc`)

| # | Stage name (UI label) | Work | Writes | Error exit |
|---|---|---|---|---|
| 1 | `uploading` | Upload already stored (section 9 PII scan passed). Marked done at run start | `uploads` row exists | — |
| 2 | `extracting_text` | Parse the brief workbook by label: IO Summary (key-value), Insertion Orders, Line Items, Guardrails. Reconcile IO budgets to total and line budgets to IO budgets (G-01) | `run_stages`; observed layer in `reasoning_traces` | `BRIEF_INVALID` (missing sheet or label), `BUDGET_MISMATCH` |
| 3 | `calling_llm` | Build the prompt (strategy.v1) from the observed facts only. Call the provider (section 10) | `llm_calls`; `output/.../prompt_*.txt` | `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR` (fallback if enabled) |
| 4 | `parsing_llm_output` | Parse JSON. Validate against `plan_schema_v1.json`. One repair retry with the error text | `output/.../raw_llm_*.txt` | `LLM_INVALID_OUTPUT` after retry |
| 5 | `validating` | Code checks: allocated ≤ total; shares sum to 100 ±0.1; amounts sum to total ±0.5; IO and line sums; dates inside flight; guardrails pass or fail. Overwrite `campaign`, `budget.total`, `kpi` with observed values | `plan_versions` (valid flag), `reasoning_traces` | `BUDGET_EXCEEDED` → `needs_review` |
| 6 | `saved` | Write `plan_v<n>.json` and traces. Run status `succeeded` (or `needs_review`) | `runs`, `plan_versions` | — |

Strategy numbers come from code. The LLM proposes the split, line items and wording. The mock provider uses the same inputs and channel priors (`strategy_svc/config/channel_mix_priors.json`) so the demo runs offline.

Budget basis. The brief defines it as advertiser-billed revenue including fees (`Revenue (Adv Currency)`). Strategy totals use the brief's currency and that basis.

### 7.2 Optimization pipeline (`optimization_svc`)

| # | Stage name (UI label) | Work | Writes | Error exit |
|---|---|---|---|---|
| 1 | `uploading` | Upload stored. PII scan passed | `uploads` | `PII_BLOCKED` at upload |
| 2 | `extracting_data` | Parse the daily CSV: skip the footer (rows whose Date is not `YYYY/MM/DD`), read by header label, coerce numbers. Load the reference brief (section 6). Check duplicate (line item, date) and the window | `run_stages` | `DATA_INVALID` (no date rows, unknown header, duplicates) |
| 3 | `building_pivots` | Pivot tables in background: by line item, by day, by channel type (Line Item Type). Written as CSV | `output/.../pivot_*.csv` | `PIVOT_FAILED` |
| 4 | `analysing` | Code only: pacing % (cumulative revenue vs budget × elapsed ÷ flight days, from the brief's pacing rule), KPI index (trailing 3 days, brief rule), quadrant (Q1 to Q4 per glossary section 3), tracking-break check, guardrail check (viewability and IVT where data exists; `not_evaluated` otherwise), next-window envelope | `reasoning_traces` (analysed) | — |
| 5 | `calling_llm` | Prompt (optimization.v2) with aggregated pivot summary and diagnosis only. No row-level data | `llm_calls` | as strategy |
| 6 | `parsing_llm_output` | Schema validation, one repair retry | `raw_llm_*` | as strategy |
| 7 | `validating` | Step size ≤ 20% per change (G-10); tracking break means no budget action (G-11); horizon total ≤ remaining budget; diagnosis numbers unchanged from stage 4 | `plan_versions` | `STEP_SIZE_EXCEEDED` → `needs_review` |
| 8 | `saved` | Write `plan_v<n>.json`. Run `succeeded` or `needs_review` | `runs`, `plan_versions` | — |

Analysis rules (code, from the glossary and the brief).

- Pacing % per line item = cumulative `Revenue (Adv Currency)` from flight start to as-of date ÷ (line budget × elapsed days ÷ flight days). Band 90–110% is on pace.
- KPI index per line item over the last 3 days of data: `target ÷ actual` for lower-is-better, `actual ÷ target` for higher-is-better. Good when ≥ 0.95.
- KPI actuals come from the daily file. CPA = `Total Media Cost` ÷ `Total Conversions`. CPCV = `Total Media Cost` ÷ `Complete Views (Video)`. CPV = `Total Media Cost` ÷ `Starts (Video)`. vCPM = `Total Media Cost` ÷ `Active View: Viewable Impressions` × 1000. Video completion rate = `Complete Views (Video)` ÷ `Starts (Video)`. Assumption A-OPT-02: "media cost" means `Total Media Cost (Advertiser Currency)`. Question Q-055.
- Quadrant (glossary section 3): pace in the 90 to 110% band and KPI index at least 0.95 → Q1 (protect and scale). Pace in band and KPI low → Q2 (fix efficiency). Pace off band (under 90% or over 110%) and KPI good → Q3 (unlock delivery). Pace off band and KPI low → Q4 (rebuild or reallocate). Over-pacing counts as off-pace. A tracking break (clicks at or above `TRACKING_BREAK_MIN_CLICKS` with zero conversions over the window, for a conversion KPI) is `not_classified`, and the action is `fix_tracking` (G-11).
- Next-window envelope per line item: remaining budget = line budget − cumulative revenue. Daily needed = remaining ÷ days left in flight. Horizon amount = daily needed × horizon days, capped at ±20% of the prior run rate (G-10). The LLM may choose actions within this envelope.

### 7.3 Chat (both use cases)

`POST /api/<svc>/v1/runs/{run_id}/chat` with `{message}`. The LLM receives: current plan JSON, last 10 chat messages, the user message, and the observed and analysed layers. It returns a `chat_response.v1` object (section 10.4).

- If `regenerate_plan` is false: store reply and four-layer breakdown. No new plan version.
- If `regenerate_plan` is true: validate the new plan as in the pipeline (stages 4 and 5 for strategy, 6 and 7 for optimization). Save as `version = latest + 1` with `parent_version` and `change_request` set. The reply says what changed.
- A reply that asks for a change but returns no valid plan is stored as a reply with `plan_changed=false` and a warning.

### 7.4 Approval and export (both use cases)

1. `POST .../approval/preview` returns `{plan_version, highlights[], budget{total, allocated, unallocated}, channel_split[] or actions_count, warnings[]}`. Highlights come from `layers.proposed.highlights`.
2. `POST .../approval` with `{plan_version, decision: "approve"}`:
   - `plan_version` must equal the latest valid version (`409 STALE_PLAN_VERSION` otherwise).
   - Run must be `succeeded` (`409 STATE_CONFLICT` otherwise).
   - Writes an `approvals` row, sets the run `approval_status = approved`, writes the Excel file to `output/.../final_plan_<run_id>.xlsx`, writes audit events.
3. `GET .../export` streams the Excel file. `409 APPROVAL_REQUIRED` if not approved.

The Excel file has these sheets.

- Strategy: `Summary`, `Channel split`, `Insertion orders`, `Line items`, `Guardrails`, `Projections`, `Four layers`, `Approval`.
- Optimization: `Summary`, `Diagnosis`, `Actions`, `Next window`, `Pivot - line item`, `Four layers`, `Approval`.

`Projections` and the observed figures sit on separate sheets, so no projected number reads as observed.

---

## 8. Auth, users and roles

- **Tables**: `users`, `sessions` (section 12).
- **Password hash**: PBKDF2-HMAC-SHA256, per-user random salt, iteration count from env (`AUTH_PBKDF2_ITERATIONS`, default 310000). Standard library only.
- **Token**: 32 random bytes, base64url. Only the SHA-256 of the token is stored in `sessions.token_hash`. Expiry from `SESSION_TTL_HOURS` (default 8).
- **Roles**: `end_user` (one environment, no switcher, no admin tab) and `admin`. A **platform admin** (no home environment) sees all active environments and can switch between them. A **client admin** (home environment set, for example `nike.admin`) sees and manages only that environment, and can add end users to it. Both see the Admin tab, scoped to the active environment.
- **Seeding**: `platform_svc/config/seed_users.json` lists usernames, roles and environments. The password for each comes from the environment variable named in `password_env`. No password is stored in the repository.
- **Login rate**: 5 failed attempts per username per 10 minutes → `429 RATE_LIMITED`. In-memory counter (V1).
- **Stub mode**: `AUTH_MODE=stub` is allowed only when `APP_ENV` is `local` or `dev` (06).

---

## 9. Compliance, privacy, security, traceability (V1 controls)

| Concern | V1 control | Where it lives | Owner doc |
|---|---|---|---|
| PII on upload | Regex scan for email, phone, card-like numbers across headers and values. A hit blocks the upload and names the column. Stored as `uploads.pii_findings` | `platform_svc/pii.py` | `governance/12_...` |
| PII to the LLM | Only aggregated figures and business names (advertiser, IO, line item, campaign). Never raw rows. Prompt built in `prompts.py` with an allow-list of fields | `strategy_svc`, `optimization_svc` | `governance/12_...` |
| Third-party routing (planned) | Every adapter gets the same aggregated payload. OpenRouter also forwards it to an upstream model vendor, so it is one more processor. Live use with client data waits for the data-processing check (G-B, Q-006, Q-061). No adapter sends raw rows or identifiers | `platform_svc/llm/openrouter.py` (planned) | `governance/12_...` |
| Synthetic data | Demo banner; the dataset folder name is recorded on each plan (`dataset_id`) | UI banner; `plan_meta.source_upload` | `01_...` |
| Answer key isolation | Upload rejects any path with `_answer_key`; the product never opens those files | `platform_svc/storage.py` | `data/08_...` section 1 |
| No write-back | `FEATURE_WRITEBACK` is not read by any code path in V1. The approval record is the only outcome | `plan_runs.py` | `governance/11_...` |
| Human approval | Approve is the only route to export. Plan version checked. Approver name and time recorded | `approvals` table | `governance/13_...` |
| Four layers | Every plan version and every chat reply stores observed, analysed, proposed, justified. Validation fails if a layer is empty | `plan_contract.py` | `governance/14_...` |
| Traceability | `trace_id` on each run; `llm_calls` row per call with prompt hash and artefact paths | `llm_calls`, `runs` | `governance/14_...` |
| Auditability | `audit_events` row for: login, failed login, upload, PII block, run start and finish, chat turn, plan version, approval, export, feedback, admin changes, environment switch | `audit.py` | `governance/14_...` |
| Explainability | Each proposed number links to an observed or analysed item (`inputs[]`). UI shows the link | `layers.analysed.calculations[].inputs` | `governance/14_...` |
| Observability | JSON log line per stage and per LLM call (run_id, env, stage, latency_ms, status). AI Ops tab reads the same table | `observability.py` | `governance/14_...` |
| Guardrails | Budget, step size (20%), viewability (70%, not CTV), IVT (2%), brand-unsafe (0.5%) from the brief, else defaults from config. Results shown pass, fail or not_evaluated | `guardrails` in plan | `governance/11_...` |
| Secrets | Only in environment variables. `.env` is git-ignored. Logs never print keys | `settings.py` | `governance/12_...` |
| Retention | V1 keeps everything in the local folder. Retention is a question (Q-022) | — | `governance/12_...` |

---

## 10. LLM adapter and prompts

### 10.1 Provider selection (environment)

`LLM_PROVIDER` is `bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter` or `mock`. `LLM_FALLBACK_PROVIDER` is `none` (default) or one of the same names, and is used only when the primary fails. The team convention is Bedrock Claude first, with the Dentsu gateway as the fallback, until D-048 superseded it. Owner instruction I-48 says OpenRouter is the provider to use. D-048 (accepted) makes `openrouter` the demo primary with `mock` as fallback, and keeps `bedrock`, `dentsu_gpt` and `gcp_vertex` selectable per container (Q-060). Adapter selection, retries and fallback are drawn in `flowDetails/llm_adapter_failover_flow.drawio`. Shared variables come from `06_config_env_vars.md` (LLM section): `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` (cloud: injected from `LLM_API_KEY_REF`), `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_MAX_OUTPUT_TOKENS`.

`bedrock` (Claude on AWS Bedrock) calls the Converse API through boto3 (`bedrock-runtime`). `modelId` = `LLM_MODEL` (for example, a `us.anthropic.claude-*` inference profile id). `system` = the prompt's system text. `messages` = the user text. `inferenceConfig` = `maxTokens` from `LLM_MAX_OUTPUT_TOKENS`, `temperature` 0. Region from `AWS_REGION`. Output text = `output.message.content[0].text`. Token usage = `usage.inputTokens` and `usage.outputTokens`. Thinking stays off.

### 10.2 Dentsu GPT-compatible client (`dentsu_gpt`)

- URL: `POST {LLM_BASE_URL}/openai/deployments/{LLM_MODEL}/chat/completions?api-version={LLM_API_VERSION}`. The model is in the path, not in the body. This is the deployment path the Dentsu gateway uses.
- Headers: `Ocp-Apim-Subscription-Key: {LLM_API_KEY}`, `x-service-line`, `x-brand` and `x-project` from `LLM_SERVICE_LINE`, `LLM_BRAND`, `LLM_PROJECT`, `Content-Type: application/json`.
- Body: `{"messages": [{"role": "system", ...}, {"role": "user", ...}], "temperature": 0, "max_tokens": LLM_MAX_OUTPUT_TOKENS}`.
- Response: `choices[0].message.content` (a string, or a list of `{type: "text"}` parts, joined), `usage.prompt_tokens`, `usage.completion_tokens`, `model`. Parsed as JSON by the caller.
- Retries on timeout, 429 and 5xx only, up to `LLM_MAX_RETRIES`, with back-off.
- Error mapping: timeout → `LLM_TIMEOUT`; other failures → `LLM_PROVIDER_ERROR`. If `LLM_FALLBACK_PROVIDER` is set, the call is repeated on that provider and every record says `fallback = true`.

The shape follows the Dentsu gateway's request convention. The approved endpoint, deployment name and provider choice are open (Q-056).

### 10.2a OpenRouter client (`openrouter`, planned)

Status: **Implemented** (I-48, D-047, approved 2026-12-10). Code: `platform_svc/src/platform_svc/llm/openrouter.py`. Tests use a mock HTTP transport only. OpenRouter is OpenAI-compatible, so the request follows the chat completions shape. One API key reaches many upstream models.

- URL: `POST {LLM_BASE_URL}/chat/completions`. `LLM_BASE_URL` is `https://openrouter.ai/api/v1`, set in `.env` and not in code. The model is in the body.
- Headers: `Authorization: Bearer {OpenRouter_APIkey}` and `Content-Type: application/json`. Optional attribution headers `HTTP-Referer` (from `OPENROUTER_SITE_URL`) and `X-Title` (from `OPENROUTER_APP_TITLE`) are sent only when set.
- Body: `{"model": LLM_MODEL, "messages": [{"role": "system", ...}, {"role": "user", ...}], "temperature": 0, "max_tokens": LLM_MAX_OUTPUT_TOKENS}`. `LLM_MODEL` is an OpenRouter slug (`<vendor>/<model>`) read from the environment. No slug is hard-coded. No `response_format` is sent, because JSON support differs by model. The prompt asks for JSON, and the schema check (`plan_schema_v1.json`, section 10.5) is the guard.
- Response: `choices[0].message.content` (a string, or a list of `{type: "text"}` parts, joined), `usage.prompt_tokens`, `usage.completion_tokens`, and `model` (the slug that answered). `llm_calls.model` records the answering slug. The upstream `provider` name, when returned, goes into the response file under the run's `llm/` folder. No new column is needed.
- Retries: on timeout, HTTP 429 and 5xx only, up to `LLM_MAX_RETRIES`, with back-off. HTTP 401, 402, 403 and 404 are not retried (bad key, no credit, no access, unknown slug).
- Error mapping: timeout → `LLM_TIMEOUT`. A blank `LLM_BASE_URL`, `OpenRouter_APIkey` or `LLM_MODEL` → `LLM_NOT_CONFIGURED` (not retried). Any other failure, including an answer with no choices or an `error` object → `LLM_PROVIDER_ERROR`. The fallback rule is the same as in 10.1.
- Data: the request carries the same aggregated payload as the other adapters (section 10.5). Whether prompts may be retained or routed to providers that retain them is a governance choice (Q-061). If Q-061 requires it, the adapter adds OpenRouter's provider data-policy preference. Verify the exact field name against OpenRouter's current API reference before build.
- Testing: unit tests use an `httpx.MockTransport`, as the Dentsu client does. V1 tests make no live call.

### 10.3 Mock provider (`mock`)

Deterministic. Given the same observed input, it produces the same plan. Used for local demo, tests and fallback. Output validates against `plan_schema_v1.json`. Its `provider.model` is `mock-deterministic`.

### 10.4 Prompt registry

| Purpose | File | `prompt_version` |
|---|---|---|
| Strategy plan | `strategy_svc/prompts/strategy_plan.md` | `strategy.v1` |
| Strategy chat | `strategy_svc/prompts/strategy_chat.md` | `strategy.v1` |
| Optimization plan | `optimization_svc/prompts/optimization_plan.md` | `optimization.v2` |
| Optimization chat | `optimization_svc/prompts/optimization_chat.md` | `optimization.v2` |

Chat response contract (`platform_svc/schemas/chat_response_schema_v1.json`):

```json
{
  "reply": "string, the answer to the human",
  "layers": {
    "observed":  ["string", "..."],
    "analysed":  ["string", "..."],
    "proposed":  ["string", "..."],
    "justified": ["string", "..."]
  },
  "regenerate_plan": false,
  "plan": null
}
```

When `regenerate_plan` is `true`, `plan` holds a full `plan.v1` document.

### 10.5 What the LLM sees and returns

- Sees: observed facts (section 7), analysed numbers, the current plan, recent chat, the human's message. Never raw rows, never identifiers beyond business names and IDs.
- Returns: the plan body (the keys listed in `doc/data/plan_json_contract_v1.md` section 1) or a chat response (chat_response.v1). Code assembles the full plan document and validates it against plan.v1. Nothing else is accepted.
- Cannot change: observed and analysed values (code overwrites them), budget totals, dates. Any drift is recorded as a warning and the code value wins.

---

## 11. API contract (V1 demo)

Conventions follow `doc/api/09_api_contract.md`. Base paths `/api/platform/v1`, `/api/strategy/v1`, `/api/optimization/v1`. JSON. Bearer token in `Authorization`. `X-Request-Id` echoed. Run responses carry `trace_id` and `X-Trace-Id`.

**Error envelope** (all services):

```json
{ "error": { "code": "BUDGET_EXCEEDED", "message": "Allocated 240000 is above the budget 235300", "request_id": "7c1e...", "trace_id": "run_...", "details": {} } }
```

**Platform**

| Method | Path | Role | Request | Response |
|---|---|---|---|---|
| POST | `/auth/login` | — | `{username, password}` | `{token, user{user_id, username, role, active_environment_id, environments[]}}` |
| POST | `/auth/logout` | any | — | `204` |
| GET | `/me` | any | — | `{user..., active_environment_id}` |
| GET | `/environments` | any | — | `{items[{environment_id, display_name, status}]}` (end users: own only) |
| POST | `/session/environment` | admin | `{environment_id}` | `{active_environment_id}` |
| GET | `/use-cases` | any | — | `{items[{use_case_id, service, label, accepts[], analysis_window_days?, horizon_days?}]}` for the active environment |
| POST | `/uploads` | any | multipart: `file`, `use_case_id` | `201 {upload_id, filename, size_bytes, sha256, pii_status: "clean", storage_uri}`; `422 PII_BLOCKED` with `details.columns[]` |
| POST | `/feedback` | any | `{run_id, rating(1..5), reason_code?, comment?}` | `201 {feedback_id}` |
| GET | `/admin/analytics` | admin | — | `{environment_id, runs{total, by_status, by_use_case}, approvals{total}, llm{calls, errors, fallbacks, avg_latency_ms}, feedback{count, avg_rating}}` |
| GET | `/admin/ai-ops` | admin | `?limit=200` | `{items[llm_calls], error_codes{}}` (no prompt text) |
| GET | `/admin/governance` | admin | `?limit=200` | `{audit_events[], uploads[], approvals[]}` |
| GET | `/admin/users` | admin | — | `{items[{user_id, username, role, environment_id, is_active}]}` |
| POST | `/admin/users` | admin | `{username, role, environment_id?, password}` | `201 {user_id}` |

**Strategy and Optimization** (`{svc}` is `strategy` or `optimization`)

| Method | Path | Role | Request | Response |
|---|---|---|---|---|
| POST | `/{svc}/v1/runs` | any | `{upload_id, use_case_id, window_days?, horizon_days?}` (optimization only for the last two) | `202 {run_id, trace_id, status: "queued"}` |
| GET | `/{svc}/v1/runs/{run_id}` | any | — | `{run_id, trace_id, use_case_id, status, stages[{name, label, status, started_at, finished_at, detail}], current_version, approval_status, error{code, message}\|null, provider{name, model, fallback}}` |
| GET | `/{svc}/v1/runs/{run_id}/plan` | any | `?version=n` (default latest) | `plan.v1` document |
| GET | `/{svc}/v1/runs/{run_id}/versions` | any | — | `{items[{version, created_at, valid, change_request, parent_version}]}` |
| POST | `/{svc}/v1/runs/{run_id}/chat` | any | `{message}` | `200 {message_id, reply, layers{observed[], analysed[], proposed[], justified[]}, regenerated: bool, plan_version, warnings[]}`; `409 STATE_CONFLICT` if the run is not ready |
| GET | `/{svc}/v1/runs/{run_id}/chat` | any | — | `{items[{message_id, role, content, layers, plan_version, created_at}]}` |
| POST | `/{svc}/v1/runs/{run_id}/approval/preview` | any | — | `{plan_version, highlights[], budget{total, allocated, unallocated}, channel_split[]\|null, actions_count\|null, warnings[]}` |
| POST | `/{svc}/v1/runs/{run_id}/approval` | any | `{plan_version, decision: "approve"}` | `201 {approval_id, plan_version, export{file_name, download_url}}`; `409 STALE_PLAN_VERSION`, `409 STATE_CONFLICT` |
| GET | `/{svc}/v1/runs/{run_id}/export` | any | — | `200` Excel file; `409 APPROVAL_REQUIRED` |
| GET | `/{svc}/v1/runs/{run_id}/pivots` | any (optimization) | — | `{items[{name, file_name, row_count, storage_uri}]}` |

Read rights. A run is readable only in the caller's active environment. A run in another environment returns `404 NOT_FOUND` (not 403, so IDs do not leak).

**Error codes used in V1**

| Code | HTTP | Meaning |
|---|---|---|
| `VALIDATION_FAILED` | 422 | Request field invalid |
| `PII_BLOCKED` | 422 | Upload has direct identifiers |
| `FILE_TYPE_NOT_ALLOWED` | 422 | Extension not accepted for the use case |
| `ANSWER_KEY_FILE_REJECTED` | 422 | Path is under `_answer_key` |
| `BRIEF_INVALID` | 422 | Brief workbook missing a sheet or label |
| `DATA_INVALID` | 422 | Daily file has no date rows, unknown header, or duplicates |
| `BUDGET_MISMATCH` | 422 | IO or line sums do not reconcile to totals |
| `BUDGET_EXCEEDED` | 200 run → `needs_review` | Allocated above budget |
| `STEP_SIZE_EXCEEDED` | 200 run → `needs_review` | Change above 20% |
| `TRACKING_FIRST` | run → `needs_review` | Budget move on a line with a tracking break (G-11) |
| `GROUNDING_FAILED` | run → `needs_review` | Identifier not in the brief or data (new ids must start with `PROP-`) |
| `LLM_NOT_CONFIGURED` | run `failed`, chat `502` | Provider settings missing for the chosen provider |
| `NOT_FOUND` (reference brief) | run `failed` | Optimization reference brief is not on the server |
| `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR` | run `failed` | Provider failure, fallback applied if enabled |
| `LLM_INVALID_OUTPUT` | run `needs_review` | Output not valid after one retry |
| `STATE_CONFLICT` | 409 | Action not allowed in the current state |
| `STALE_PLAN_VERSION` | 409 | Approve sent with an old version |
| `APPROVAL_REQUIRED` | 409 | Export before approval |
| `UNAUTHENTICATED`, `FORBIDDEN`, `NOT_FOUND`, `RATE_LIMITED` | 401, 403, 404, 429 | Standard |

---

## 12. Data model (V1 tables)

All tables are in the default schema. PK = primary key, FK = foreign key. Column types are dialect-neutral in V1 (text, int, bool, real, json = TEXT holding JSON). Timestamps are UTC ISO-8601 TEXT. A move to `timestamptz` and native `jsonb` is a V2 migration. `environment_id` is a text FK to `environments` on every tenant table.

| Table | Columns (type) | PK | FK | Notes |
|---|---|---|---|---|
| `environments` | environment_id (text), display_name (text), client_name (text), status (text: active, disabled), created_at | environment_id | — | Seeded from registry |
| `users` | user_id (text), username (text unique), password_hash (text), role (text: end_user, admin), environment_id (text null), is_active (bool), created_at | user_id | environment_id → environments (null = all, admins only) | Passwords hashed |
| `sessions` | token_hash (text), user_id (text), active_environment_id (text), expires_at, created_at | token_hash | user_id → users; active_environment_id → environments | Opaque tokens |
| `uploads` | upload_id (text), environment_id (text), use_case_id (text), service (text), filename (text), size_bytes (int), sha256 (text), storage_uri (text), pii_status (text: clean, blocked), pii_findings (json), uploaded_by (text), created_at | upload_id | environment_id; uploaded_by → users | Index on (environment_id, sha256); duplicates allowed and audited |
| `runs` | run_id (text), environment_id (text), service (text), use_case_id (text), upload_id (text), trace_id (text), status (text), current_version (int), approval_status (text: none, approved), error_code (text null), error_message (text null), provider_name (text), model (text), fallback (bool), export_uri (text null), created_by (text), created_at, updated_at | run_id | environment_id; upload_id → uploads; created_by → users | `stages` kept as JSON column `stages_json` |
| `plan_versions` | plan_version_id (text), run_id (text), environment_id (text), version (int), parent_version (int null), change_request (text null), plan_uri (text), plan_sha256 (text), valid (bool), validation_json (json), created_at | plan_version_id | run_id → runs; environment_id | unique (run_id, version) |
| `chat_messages` | message_id (text), run_id (text), environment_id (text), role (text: user, assistant), content (text), layers_json (json null), plan_version (int null), regenerated (bool), created_by (text), created_at | message_id | run_id → runs | |
| `reasoning_traces` | trace_row_id (text), run_id (text), environment_id (text), plan_version (int null), layer (text: observed, analysed, proposed, justified), payload_json (json), created_at | trace_row_id | run_id → runs | `layer` check constraint |
| `llm_calls` | llm_call_id (text), run_id (text), environment_id (text), purpose (text: strategy_plan, strategy_chat, optimization_plan, optimization_chat), provider_name (text), model (text), prompt_version (text), prompt_sha256 (text), prompt_uri (text), response_uri (text null), status (text: ok, error, fallback), error_code (text null), latency_ms (int), input_chars (int), output_chars (int), created_at | llm_call_id | run_id → runs | No prompt text in the row |
| `approvals` | approval_id (text), run_id (text), environment_id (text), plan_version (int), decision (text: approved), approved_by (text), plan_sha256 (text), comment (text null), approved_at | approval_id | run_id → runs; approved_by → users | |
| `feedback_ratings` | feedback_id (text), run_id (text), environment_id (text), rating (int 1..5), reason_code (text null), comment (text null), created_by (text), created_at | feedback_id | run_id → runs; created_by → users | |
| `audit_events` | event_id (text), environment_id (text null), actor_user_id (text null), action (text), entity_type (text), entity_id (text null), request_id (text), detail_json (json), created_at | event_id | actor_user_id → users | Append-only (no update or delete in code) |

Indexes: `runs(environment_id, created_at)`, `llm_calls(environment_id, created_at)`, `audit_events(environment_id, created_at)`, `uploads(environment_id, sha256)` (not unique).

Schema changes after this point go through a numbered SQL migration folder (`platform_svc/migrations/0001_v1.sql`), applied at start-up.

---

## 13. Configuration (V1 additions to `06_config_env_vars.md`)

| Variable | Example | Default | Notes |
|---|---|---|---|
| `APP_ENV` | `local` | `local` | `local`, `dev`, `demo`, `prod` |
| `DATABASE_URL` | `sqlite:///localOnly/control.db` | same | see 3.2 |
| `OBJECT_STORE_BASE_URI` | `localOnly` or `s3://media-engine-demo/uploads` | `localOnly` | local folder or S3 URI (section 3.1) |
| `OBJECT_STORE_ENDPOINT` | `http://localhost:9000` | empty | optional, for MinIO |
| `DEMO_DATA_ROOT` | `doc/data/CH031_.../CH031_DV360_Synthetic_Datasets` | that path | reference briefs |
| `LLM_PROVIDER` | `mock` | `mock` | `bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter` or `mock` |
| `LLM_FALLBACK_PROVIDER` | `mock` | `none` | `none` or one provider name above; used only when the primary fails; the record says `fallback=true` |
| `LLM_API_KEY` | (secret) | — | Dentsu subscription key (`dentsu_gpt`); in cloud injected from `LLM_API_KEY_REF`. The OpenRouter key is `OpenRouter_APIkey` (D-051) |
| `LLM_API_VERSION`, `LLM_SERVICE_LINE`, `LLM_BRAND`, `LLM_PROJECT` | `<api version>`, `<service line>`, `<brand>`, `<project>` | empty | Dentsu gateway (`dentsu_gpt` only) |
| `AWS_REGION` | `<aws region>` | — | Bedrock (`bedrock` only) |
| `LLM_BASE_URL` | `https://openrouter.ai/api/v1` | — | Endpoint for `openrouter` and `dentsu_gpt` (required); not used by `bedrock` or `mock` |
| `OPENROUTER_SITE_URL`, `OPENROUTER_APP_TITLE` | `<site url>`, `<app title>` | empty | Optional OpenRouter attribution headers (`openrouter` only); sent only when set |
| `AUTH_MODE` | `stub` | `stub` | stub only in local and dev |
| `AUTH_PBKDF2_ITERATIONS` | `310000` | `310000` | |
| `SESSION_TTL_HOURS` | `8` | `8` | |
| `SEED_PASSWORD_*` | (name listed in `seed_users.json`) | — | secret, from `.env` (git-ignored) |
| `DEFAULT_WINDOW_DAYS` | `15` | `15` | optimization analysis window |
| `DEFAULT_HORIZON_DAYS` | `15` | `15` | optimization proposal horizon |
| `MAX_STEP_SIZE_PCT` | `20` | `20` | G-10 |
| `PACING_BAND_LOW_PCT` / `PACING_BAND_HIGH_PCT` | `90` / `110` | `90` / `110` | playbook |
| `KPI_GOOD_INDEX` | `0.95` | `0.95` | playbook |
| `TRACKING_BREAK_MIN_CLICKS` | `100` | `100` | clicks in window with zero conversions = tracking break (G-11); default is a demo value, SME to confirm |
| `LLM_MAX_OUTPUT_TOKENS` | `8000` | `8000` | raised from the 06 default of 2000: a full plan body does not fit in 2000 tokens (decision D-033) |
| `CHANNEL_MIX_PRIORS_FILE` | `strategy_svc/config/channel_mix_priors.json` | same | strategy mock and prompt hints |
| `USE_CASES_FILE` | `platform_svc/config/demo_use_cases.json` | same | |
| `ENVIRONMENTS_FILE` | `platform_svc/config/environments.json` | same | |
| `SEED_USERS_FILE` | `platform_svc/config/seed_users.json` | same | |
| `CAMPAIGN_FOLDERS_ROOT` | `localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets` | `DEMO_DATA_ROOT` | Server folder with one sub-folder per campaign (media brief and CSV files). Optimization container only (D-052) |
| `KPI_CATALOGUE_FILE` | `optimization_svc/config/kpi_catalogue.json` | same | KPI catalogue: fields, metrics, objectives, breakdowns, file roles (D-053) |
| `VITE_API_BASE` | `/api` | `/api` | front end |

---

## 14. Acceptance (V1 demo script)

1. Log in as `nike.planner`. Strategy tab. Upload DS01 brief (`.xlsx`). Stages reach `saved`. Plan v1 shows budget 235,300 USD, split across social, programmatic and search summing to 235,300, IOs and line items reconciling, four layers present.
2. Chat: "What is the programmatic share and why?" → reply with reasoning, no new version. Chat: "Shift 5 points from social to search." → new version v2 with split updated and total unchanged.
3. Approve strategy → modal → "Let me review once again" closes with no change. Approve → Download Excel appears. Download opens with the sheets listed in 7.4.
4. Log in as `nike.admin` → Admin tab shows the run, the approval and the LLM call in AI Ops; governance shows the upload and PII scan.
5. Admin switches environment to Target. Nike runs are not visible. `nike.planner` login cannot switch environments.
6. Optimization tab. Choose campaign DS01 and select folder and run. Stages through `saved`. Pivot files exist. Diagnosis shows pacing %, KPI index and quadrant per line. Actions stay within 20%. Chat and approve as in 2 and 3.
7. Upload a file containing an email column → `422 PII_BLOCKED` names the column; an event is audited.
8. Run with `LLM_PROVIDER=dentsu_gpt` and no reachable endpoint → `LLM_PROVIDER_ERROR`; with `LLM_FALLBACK_PROVIDER=mock` the run continues and every trace says `fallback=true`.
9. Run with `LLM_PROVIDER=openrouter` and `LLM_API_KEY` blank → `LLM_NOT_CONFIGURED`. With a rejected key → `LLM_PROVIDER_ERROR`, not retried. With `LLM_FALLBACK_PROVIDER=mock` both runs continue and are labelled `fallback=true`. Needs the `openrouter` adapter (D-047).

Automated: `pytest` covers the parsers (DS01 and DS02 numbers), the analysis functions, schema validation of mock output, budget checks, and the approval gate. `scripts/smoke_test.py` runs steps 1 to 3 and 6 against a running backend with the mock provider. Each live adapter's request shape (`bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter`) is tested against a mock HTTP transport, with no live call.

---

## 15. Open items (questions in `doc/questions/domain_expert_questions.csv`)

- Q-052: confirm DS01 and DS02 as the two demo use cases.
- Q-053: optimization reads targets and budgets from the reference brief (A-OPT-01). Accept, or supply another source.
- Q-054: meaning of "line number file number 2 to 10" (multi-select in V2).
- Q-055: cost basis for KPI actuals (A-OPT-02) and the 3-day KPI window.
- Q-056: which provider is approved for the demo (Bedrock Claude as the planned primary, or the Dentsu gateway as the fallback), and the approved model id or deployment name. Read with Q-060: OpenRouter is the owner's stated route (I-48).
- Q-057: environment and admin scope (does a platform admin see every client environment?).
- Q-058: SME playbook split rules by objective and market (replaces the demo priors in `strategy_svc/config/channel_mix_priors.json`).
- Q-059: the brief and daily file layouts accepted from clients beyond the CH031 pack (for example a different sheet name for line items).
- Q-062: CTC and CTI definitions (assumed in config). Q-063: six campaigns that cannot fit the budget under the 20 percent step. Q-064: PII exclusion policy for folders (D-055).
- Q-060: confirm OpenRouter as the demo route (I-48, D-048), the approved model slugs, and whether OpenRouter is the primary with `mock` as fallback.
- Q-061: data-processing approval for OpenRouter as a third-party router (gate G-B), and whether routing must exclude providers that retain prompts.

## 16. Local runtime: four containers on localhost (2026-12-10)

Decisions D-043 to D-046.

| Container | Folder | Address | What it serves |
|---|---|---|---|
| platform_svc | `platform_svc/` | http://127.0.0.1:8100 | Sign-in, environments, use cases, uploads (PII gate), feedback, admin. Runs migrations and seeds at start-up |
| strategy_svc | `strategy_svc/` | http://127.0.0.1:8101 | Strategy runs, plan, chat, approval, Excel export, brief facts |
| optimization_svc | `optimization_svc/` | http://127.0.0.1:8102 | Optimization runs, pivots, analysis summary, plan, chat, approval, export |
| frontend_svc | `frontend_svc/` | http://127.0.0.1:5190 | The UI (Vite dev server). Proxies /api/platform, /api/strategy and /api/optimization to the containers above |

API documentation: each container serves `/api/docs` on its own address. Each container answers `GET /health` without a token.

**Environment files.** Each container reads `<container>/.env`, created from `<container>/.env.example` by `scripts/setup_local.ps1`. Nothing secret is committed. The LLM keys are blank until given.
- `DATABASE_URL`, `OBJECT_STORE_BASE_URI` and `DEMO_DATA_ROOT` must be the same in all containers.
- The LLM choice is per container: `LLM_PROVIDER` in `strategy_svc/.env` and in `optimization_svc/.env` can differ. Values: `mock` (default, offline), `bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter`. `LLM_FALLBACK_PROVIDER` names one provider used only when the primary fails; the answer is then labelled `fallback=true`.
- Provider settings: Bedrock uses `LLM_MODEL` and `AWS_REGION` with AWS credentials from the default chain. The Dentsu gateway uses `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (deployment), `LLM_API_VERSION` and the optional `LLM_SERVICE_LINE`, `LLM_BRAND`, `LLM_PROJECT`. Vertex AI uses `GCP_PROJECT_ID`, `GCP_LOCATION`, `LLM_MODEL` (a Gemini model) and either `GCP_SERVICE_ACCOUNT_FILE` or `LLM_API_KEY` as an access token. OpenRouter uses `LLM_BASE_URL` (`https://openrouter.ai/api/v1`), `OpenRouter_APIkey` (the OpenRouter key), `LLM_MODEL` (a `<vendor>/<model>` slug), and the optional `OPENROUTER_SITE_URL` and `OPENROUTER_APP_TITLE`.
- `scripts/run_service.py` clears the template keys from the process before it loads the file, so a machine-level variable cannot override a container's settings.

**Start and stop.** `start.bat` (repository root) runs `scripts/setup_local.ps1` when something is missing, starts platform_svc and waits for `/health`, then starts strategy_svc and optimization_svc and waits for each, then starts the UI. Each container has its own window and `run_*.bat`. `stop.bat` stops the four ports.

**Shared store and locks.** The four containers share one SQLite file for the demo. Connections wait up to 30 seconds for a lock. Under PostgreSQL (cloud) the same code path applies with one database per client environment (D-030).

**Restart rule.** A container that stops during a run leaves that run queued or running. At its next start, the container marks those runs `failed` with `INTERRUPTED`. The planner runs again from the upload.

**Folder layout of the service containers.**
- strategy_svc: `main.py`, `api/` (routes), `models/` (constants), `services/` (facts, assembly, checks, payload, pipeline, chat, mock responder), `ingest/` (stored brief to brief facts), `export/` (Excel), `config/` (channel priors), `prompts/`, `migrations/` (brief facts table), `fixtures/` (expected numbers for DS01 and DS02), `tools/` (smoke run over HTTP), `tests/`.
- optimization_svc: `main.py`, `api/`, `models/`, `ingest/` (campaign folder, daily file, reference brief), `analytics/` (pivots, analysis), `services/`, `export/`, `config/` (KPI definitions), `prompts/`, `migrations/` (analysis summary table), `fixtures/`, `tools/`, `tests/`.
- platform_svc: the shared library (`src/platform_svc/`), `llm/` adapters, `migrations/`, `schemas/` (plan and chat contracts), `config/`, `fixtures/`, `tools/` (environment check, user creation), `tests/`. Its `prompts/` folder is empty by design: the platform makes no LLM calls.

## 17. Layout, theme and LLM routing (2026-12-11)

- **Layout (I-55, D-057).** The workspace has two columns: left 70% for the strategy or optimization work (input, stages, AI output, approval bar); right 30% for the review and approval chat. Narrow screens stack the columns (existing breakpoint).
- **Theme (D-057).** Plain CSS variables in `frontend_svc/src/styles/app.css`, taken from the palette of the team's flow diagrams: light grey board, white panels with a blue top edge, dark blue top bar, and green, purple and yellow for the four layers.
- **LLM routing (I-54, D-058).** Every LLM call of the strategy and optimization services (plan, repair, chat) goes through the OpenRouter adapter when `LLM_PROVIDER=openrouter`. The model id is `OPENROUTER_MODEL`. JSON mode is on by default. There is no silent fallback to the mock in these services (`LLM_FALLBACK_PROVIDER=none`).
- **Model answers (D-059).** Each prompt states the exact answer shape. Code sets the money after the answer: channel amounts from the shares, insertion-order and line budgets from the brief and the approved actions.
