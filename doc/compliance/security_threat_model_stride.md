# Security threat model (STRIDE) — Media Strategy & Optimization Engine V1

Status: Draft (added 2026-12-11)
Checklist items covered: SEC-01
Owner role: Security lead (with the product owner and the engineering lead)

## 1. Scope and method

- Scope: the V1 hackathon build (synthetic DV360 data, tenants `nike` and `target`) and the cloud target in `deployment/infra` (AWS and GCP Terraform).
- Method: STRIDE per data-flow element. Each row gives the threat, the control that exists today with code evidence, and the gap.
- Flows covered: upload, LLM call, chat, approval, export, admin.
- Evidence source for verified facts: `doc/compliance/2026-12-11_evidence_db_and_code_checks.md` and the files cited below (read on 2026-12-11).

## 2. Data-flow elements and trust boundaries

| # | Element | Type | Trust boundary crossed |
|---|---|---|---|
| E1 | Browser (React app, token in `sessionStorage`) | External entity | Internet to load balancer |
| E2 | Frontend nginx container (static files only) | Process | Load balancer to container |
| E3 | Platform API (`/api/platform/v1`: login, uploads, admin) | Process | Load balancer to container |
| E4 | Strategy API (`/api/strategy/v1`) | Process | Load balancer to container |
| E5 | Optimization API (`/api/optimization/v1`) | Process | Load balancer to container |
| E6 | Database (local SQLite `localOnly/control.db`; cloud Postgres `media_engine_v1`) | Data store | Container to managed DB |
| E7 | Object storage (local `localOnly/`; cloud S3 or GCS bucket) | Data store | Container to bucket |
| E8 | LLM providers (OpenRouter, Dentsu GPT gateway, Bedrock, Vertex, mock) | External entity | VPC egress to internet or cloud API |
| E9 | Shared campaign folder (`CAMPAIGN_FOLDERS_ROOT`) | Data store | Container file system |

Notes:
- There are no HTTP calls between the three APIs. They share one Python library (`platform_svc`) and one database (grep for `*_SVC_BASE_URL` and `httpx.` outside `llm/` found no use).
- The load balancer routes `/api/<svc>/*` to each API and everything else to nginx (`deployment/infra/aws/alb.tf:57-72`, `deployment/infra/gcp/lb.tf:2,36-44`).

## 3. STRIDE per element

Legend: S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege.

### E1 Browser and E2 Frontend nginx

| STRIDE | Threat | Existing control (evidence) | Gap |
|---|---|---|---|
| S | Stolen bearer token replayed | Opaque 256-bit token (`secrets.token_urlsafe(32)`, `platform_svc/src/platform_svc/services/auth.py:119`); server stores only its SHA-256 (`auth.py:41-42,121-123`); expiry `SESSION_TTL_HOURS` default 8 (`common/settings.py:79`) | No idle timeout; no token binding |
| T | Script injection via model text or file values | React escapes output; no `dangerouslySetInnerHTML` or `innerHTML` in `frontend_svc/src` (evidence doc) | No Content-Security-Policy (`deployment/docker/frontend/default.conf.template`) |
| I | Token theft by XSS (token in `sessionStorage`, `frontend_svc/src/api/client.js:28,128`) | Escaped rendering (above) | No CSP; token readable by any script on the origin |
| I | Clickjacking, MIME sniffing | `X-Frame-Options DENY`, `X-Content-Type-Options nosniff`, `Referrer-Policy no-referrer` (`default.conf.template:11-13`) | `/assets/` location sets its own `add_header` (`:15-19`); by nginx inheritance rules the security headers are then not sent on assets. No HSTS. Not verified by a header scan |
| D | Request floods | ALB/Cloud LB only | No WAF or Cloud Armor in Terraform |
| E | User opens Admin tab | Tab hidden for non-admin (`frontend_svc/src/App.jsx:53-54,152`) and enforced server-side (E3) | None for V1 |

### E3 Platform API (login, uploads, admin)

| STRIDE | Threat | Existing control (evidence) | Gap |
|---|---|---|---|
| S | Password guessing | PBKDF2-SHA256, 310,000 iterations (`auth.py:24-38`, `settings.py:78`); 429 `RATE_LIMITED` after `LOGIN_MAX_FAILURES` (default 5) in 10 minutes (`auth.py:59-74,112`) | Limiter is in memory, per process, per username; lost on restart; no alert; no MFA; no SSO (`AUTH_MODE` is read in `settings.py:77` but not used anywhere) |
| T | Malicious upload (path, type, size) | `safe_filename`; `_answer_key` rejected; extension allow-list per use case; `MAX_UPLOAD_MB` (`api/routes_platform.py:116-125`); object keys refuse `..` (`common/store.py` `key()`) | No malware scan; no zip/XML bomb guard; `.xlsm` accepted by config (`platform_svc/config/demo_use_cases.json`) |
| T | PII enters the system | PII scan blocks direct identifiers before storage (`routes_platform.py:129-153`, `services/pii.py`) | Scan parses only `.xlsx` as a workbook (`routes_platform.py:87`); `.xlsm` goes to the CSV path (see `security_controls_assessment_v1.md`, SEC-06) |
| R | User denies an upload or admin action | `audit_events` rows for upload, PII block, login, logout, environment switch, user creation (`routes_platform.py:147`, `auth.py:116,124,152,165,204`) | `audit_events` is an ordinary table; no tamper evidence or write-once store |
| I | Error leaks input or stack | Validation errors do not echo values; unhandled errors return a request id only (`api/http.py:45-56`) | `/api/docs` and `/api/openapi.json` are on in every environment (`http.py:31-32`) |
| E | Non-admin calls admin route; client admin reaches another tenant | `require_admin` (`auth.py:183-186`) on admin routes; client admin limited to home environment (`routes_platform.py:243-262`, `auth.py:169-172`) | None found for V1 routes |

### E4 Strategy API and E5 Optimization API (runs, chat, approval, export)

| STRIDE | Threat | Existing control (evidence) | Gap |
|---|---|---|---|
| S | Caller acts in another tenant | Every run read filters on `environment_id` of the session (`services/plan_runs.py:279-284`); one test proves `target.planner` gets 404 on a `nike` run (`optimization_svc/tests/test_optimization_api.py:168-171`) | Test covers one direction and one service only |
| T | Prompt injection through brief cells, CSV values or chat | Output parsed as JSON and validated by schema and code before saving (`platform_svc/schemas/plan_contract.py`, `plan_runs.py:144-161`); the model has no tools; no write-back path (evidence doc) | No explicit "treat as data" wording found in `strategy_svc/prompts` or `optimization_svc/prompts`; no injection test set |
| T | Plan changed after approval | Approval stores `plan_sha256` (`plan_runs.py:474-478`); stale version refused (`:467-469`) | None for V1 |
| R | Approver denies approval | `approvals` row plus `plan_approved` audit event (`plan_runs.py:474-487`) | Same tamper-evidence gap as E3 |
| I | Excel formula injection in export | — | No escaping of cells starting `=`, `+`, `-`, `@` (evidence doc) |
| D | Cost abuse (denial of wallet) | Chat message max 2,000 chars (`models/requests.py`); `LLM_MAX_OUTPUT_TOKENS`; `LLM_TIMEOUT_SECONDS` (`settings.py:69-71`) | No per-user or per-tenant run or token quota; each run starts a new thread (`plan_runs.py:250`) |
| E | Planner approves own plan | — | Any signed-in user of the environment can approve, including the run creator (`plan_runs.py:458-478`). See `iam_approval_matrix_and_segregation_of_duties.md` |

### E6 Database

| STRIDE | Threat | Existing control (evidence) | Gap |
|---|---|---|---|
| S/E | Direct DB access from internet | RDS `publicly_accessible = false`, SG from containers only (`aws/data_stores.tf:83`, `aws/network.tf:219-231`); Cloud SQL `ipv4_enabled = false` (`gcp/data_stores.tf:48-51`) | One DB user `media_admin` for all services (`aws/data_stores.tf:10`) |
| T | SQL injection | Parameterised SQL through SQLAlchemy `text()` with bind values (all route files) | One f-string builds the column list in `plan_runs.py:121`; values remain bound. Low risk |
| I | Data read at rest or in transit | `storage_encrypted = true` (RDS); Cloud SQL encrypted by default | `DATABASE_URL` has no `sslmode=require` (`aws/data_stores.tf:99`, `gcp/data_stores.tf:80`). Local SQLite file is not encrypted |
| D | DB loss | RDS 7-day backups; Cloud SQL PITR (see `bcp_resilience_backup_and_recovery.md`) | Single zone; `/health` does not check the DB (`http.py:58-62`) |

### E7 Object storage

| STRIDE | Threat | Existing control (evidence) | Gap |
|---|---|---|---|
| T | Overwrite or delete of inputs and plans | S3 and GCS versioning on (`aws/data_stores.tf:33-39`, `gcp/data_stores.tf:20-22`) | Task role may `s3:DeleteObject` (`aws/compute.tf:115`) |
| I | Public bucket | Public access blocked (`aws/data_stores.tf:51-57`; `gcp/data_stores.tf:17`) | SSE-S3 (AES256), not KMS; no bucket policy denying non-TLS |
| I | Prompts and raw answers kept in clear | Stored under the run prefix, tenant-scoped key (`plan_runs.py:184-192`, `store.py` `key()`) | Retention not enforced |
| D | Storage not used in cloud | — | Terraform sets `OBJECT_STORE_BUCKET`; the code reads `OBJECT_STORE_BASE_URI` (`aws/compute.tf:33`, `settings.py:41`). In cloud the app would write to container disk. Not verified at runtime |

### E8 LLM providers

| STRIDE | Threat | Existing control (evidence) | Gap |
|---|---|---|---|
| S | Calls to a wrong endpoint | Endpoint and model only from env vars (`settings.py:49-75`) | No egress allow-list (`aws/network.tf:211-216` allows all outbound) |
| I | Client data retained or used for training by provider | PII gate before storage; aggregates sent | OpenRouter request has no provider-routing or data-collection setting (`platform_svc/src/platform_svc/llm/openrouter.py:55-62`) |
| T | Model output used unchecked | JSON extraction and schema validation; invalid output marks `needs_review` | — |
| D | Provider outage or 429 | Retries with back-off, optional fallback labelled `fallback=true` (`llm/core.py` `call_llm`) | Fallback to `mock` is possible by config; mock output is not a real analysis |
| R | Which model answered | `llm_calls` row with provider, model (served slug), prompt hash, latency (`plan_runs.py:184-214`) | — |

### E9 Shared campaign folder

| STRIDE | Threat | Existing control (evidence) | Gap |
|---|---|---|---|
| I | Tenant reads another tenant's folder | Folder must be enabled for the caller's environment in the use-case config (`optimization_svc/src/optimization_svc/api/routes.py:69,89-91`); `_` folders skipped (`ingest/campaign_folder.py:45-56`) | Folder root is shared, not tenant-prefixed; isolation depends on config file only |
| T | Folder content changed between selection and run | Manifest SHA-256 recorded (`routes.py:107-123`) | Run does not re-check the manifest hash. Not verified |

## 4. Top risks (ranked)

| Rank | Risk | Elements | Tracked in |
|---|---|---|---|
| 1 | Self-approval and single approver regardless of budget | E4, E5 | `iam_approval_matrix_and_segregation_of_duties.md` |
| 2 | No SSO/MFA; OIDC mode required by Terraform for demo but not implemented | E3 | `iam_access_lifecycle_and_privileged_access.md` |
| 3 | No egress allow-list; no OpenRouter data-collection deny | E8 | `vendor_llm_provider_configuration_checklist.md` |
| 4 | Excel formula injection; no CSP | E1, E4, E5 | `security_controls_assessment_v1.md` |
| 5 | Terraform and code env names disagree (object store, LLM key) | E7, E8 | `bcp_resilience_backup_and_recovery.md` |

## Gaps and open actions

- This model has not been reviewed by InfoSec. No mitigation in it is approved.
- Data-flow diagram (`.drawio`) not drawn yet; add one flow per file under `doc/flowDetails/` once approved.
- Mitigations are not yet tracked as tickets with owners and dates.
- Several rows say "Not verified": header scan, runtime object-store behaviour in cloud, manifest re-check.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Security lead (InfoSec) | | | |
| Product owner | | | |
| Engineering lead | | | |
