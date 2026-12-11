# Security controls assessment V1 (SEC-01 to SEC-20)

Status: Draft (added 2026-12-11)
Checklist items covered: SEC-02, SEC-06, SEC-07, SEC-08, SEC-09, SEC-11, SEC-12, SEC-13, SEC-14, SEC-15, SEC-16, SEC-17, SEC-20 (summary rows also for SEC-01, SEC-03 to SEC-05, SEC-10, SEC-18, SEC-19)
Owner role: Security lead (with the engineering lead)

## 1. Basis

- Assessed against the code and configuration in the repository on 2026-12-11 (branch `sd_v1`). Read-only checks; nothing was changed.
- Status values: **Implemented**, **Partial**, **Missing**. "Not verified" means no test or scan was run.
- Fixes are described only. None is implemented by this document.
- Verified facts shared with the data and code check: `doc/compliance/2026-12-11_evidence_db_and_code_checks.md`.

## 2. Summary

| ID | Control | Status | Main evidence | Recommended fix |
|---|---|---|---|---|
| SEC-01 | Threat model | Partial | `doc/compliance/security_threat_model_stride.md` (draft) | InfoSec review; track mitigations as tickets |
| SEC-02 | ASVS L2 review | Partial | Section 3 below | Complete a full ASVS L2 checklist before production |
| SEC-03 | OWASP LLM Top 10 | Partial | `doc/compliance/security_owasp_llm_top10_mapping.md` | Sign off accepted risks |
| SEC-04 | Prompt injection contained | Partial | No tools; schema validation (`platform_svc/src/platform_svc/schemas/plan_contract.py`) | Data-only prompt framing; injection test set |
| SEC-05 | Safe output in UI and Excel | Partial | UI escaped; Excel not escaped | Prefix risky cells with `'` or store as text in all export writers |
| SEC-06 | Upload hardening | Partial | Section 4 | Reject `.xlsm`; zip-bomb limits; malware scan in cloud |
| SEC-07 | Headers, CORS, CSRF, rate limits | Partial | Section 3 | CSP, HSTS, header fix on `/assets/`, API rate limits |
| SEC-08 | Debug, mock, demo paths off in prod | Missing | Section 5 | Start-up refusal of `mock`/`stub` outside dev; docs off in prod |
| SEC-09 | No secrets in code or git | Partial | Only `*.env.example` tracked; `.gitignore:5-8,41-42`; no scanner in CI | Add a secret scanner (for example gitleaks) to `ci.yml` |
| SEC-10 | Key rotation | Partial | `deployment/runbooks/rotate-secret.md`; `doc/compliance/security_key_management_and_rotation.md` | Owners, periods, first rotation test |
| SEC-11 | Encryption in transit | Partial | Section 6 | `sslmode=require`; GCP SSL policy TLS 1.2 |
| SEC-12 | Encryption at rest | Partial | Section 6 | KMS/CMEK where a client needs it |
| SEC-13 | Private services, egress allow-list | Partial | Section 7 | Egress allow-list to approved LLM endpoints |
| SEC-14 | SCA and SBOM | Missing | `deployment/pipelines/test.sh` runs `npm ci --no-audit`; runtime pins are `>=` | Add pip-audit / npm audit and SBOM per release; pin versions |
| SEC-15 | Container hardening | Partial | Section 8 | Pin base digests; non-root nginx; scan in CI |
| SEC-16 | SAST and DAST | Missing | No SAST/DAST step in `.github/workflows/*.yml` | Add SAST in CI; DAST on staging |
| SEC-17 | Independent pen test | Missing | No report in repo | Commission before production |
| SEC-18 | Denial-of-wallet limits | Partial | Token/timeout caps only (`common/settings.py:69-71`) | Per-user and per-tenant quotas |
| SEC-19 | Incident response plan | Partial | `doc/compliance/security_incident_response_plan.md` (draft) | Fill contacts; run tabletop |
| SEC-20 | Cloud baseline (CIS) | Missing | Section 9 | IaC scan (for example tfsec/checkov) and CSPM |

## 3. Web application controls (ASVS-style, SEC-02 and SEC-07)

| Area | Finding | Evidence | Status | Fix |
|---|---|---|---|---|
| Authentication | PBKDF2-SHA256, 310,000 iterations, random 16-byte salt, constant-time compare | `platform_svc/src/platform_svc/services/auth.py:24-38`; `common/settings.py:78` | Implemented | Checklist asks bcrypt or argon2; PBKDF2 at this count meets OWASP guidance. Record as decision |
| Password rules | Minimum 12 chars on user creation | `auth.py:195-196`; `models/requests.py` `UserIn` | Partial | No breached-password check; no change or reset route |
| Login throttling | 429 after `LOGIN_MAX_FAILURES` (5) in 10 min, per username, in memory | `auth.py:59-74` | Partial | Shared store (DB or cache) so it survives restarts and multiple tasks; alert on bursts |
| Session token | Bearer token, 32 random bytes; DB stores SHA-256 only; TTL `SESSION_TTL_HOURS` (8); logout deletes row | `auth.py:119-123,150-153`; `settings.py:79` | Partial | No idle timeout; doc 12 section 5.1 proposes 60 minutes |
| Session cookies (Secure, HttpOnly, SameSite) | Not used. Token in `sessionStorage` | `frontend_svc/src/api/client.js:28,128` | N/A today | If moved to cookies, set all three flags; otherwise CSP is the main XSS defence |
| CSRF | No cookies are used for auth; the bearer header must be added by script, so classic CSRF does not apply | `auth.py:175-180` | Implemented (by design) | Re-assess if cookies are introduced |
| CORS | No `CORSMiddleware`; frontend and API share one origin behind the load balancer | Evidence doc; `deployment/infra/aws/alb.tf:57-72` | Implemented (same-origin) | Keep off; if a second origin is needed, allow only `FRONTEND_PUBLIC_URL` |
| Security headers (frontend) | `X-Content-Type-Options`, `X-Frame-Options DENY`, `Referrer-Policy` set | `deployment/docker/frontend/default.conf.template:11-13` | Partial | Add CSP and HSTS. The `/assets/` block has its own `add_header` (`:15-19`), so nginx does not inherit the server-level headers there; repeat them in that block |
| Security headers (API) | API responses go from ALB straight to FastAPI; only `X-Request-Id` is added | `platform_svc/src/platform_svc/api/http.py:34-39` | Missing | Add `nosniff`, `Cache-Control: no-store` and HSTS on API responses |
| Error handling | No stack traces or input echo in responses | `http.py:45-56` | Implemented | — |
| Request id | Taken from caller header without validation | `http.py:36` | Partial | Validate length and characters before logging |
| API docs | `/api/docs` and `/api/openapi.json` on in every environment | `http.py:31-32` | Partial | Turn off when `APP_ENV` is not `local`/`dev`. Through the ALB these paths fall to the frontend rule (not routed); Not verified on GCP |
| Authorisation | Server-side role and tenant checks on every route | `doc/compliance/iam_access_control_matrix.md` | Implemented | Add per-route negative tests |
| Rate limit on run APIs | None | `platform_svc/src/platform_svc/services/plan_runs.py:309-344` | Missing | See SEC-18 proposal in the LLM mapping doc |

## 4. Upload hardening (SEC-06)

| Check | Finding | Evidence | Status |
|---|---|---|---|
| Type allow-list | Extension must be in the use case `accepts` list | `api/routes_platform.py:119-120`; `platform_svc/config/demo_use_cases.json` | Implemented |
| Content check | No magic-byte or MIME check; `.csv` is decoded as text, `.xlsx` opened by openpyxl | `routes_platform.py:85-103` | Partial |
| Size limit | `MAX_UPLOAD_MB` (25); whole file read into memory first | `routes_platform.py:121-125` | Partial (check after full read) |
| Macro files rejected | `.xlsm` is in `accepts` and in `EXTRACTORS` | `demo_use_cases.json`; `strategy_svc/src/strategy_svc/ingest/extractors.py:102` | Missing |
| `.xlsm` and the PII scan | The scan opens only `.xlsx` as a workbook (`routes_platform.py:87`). A `.xlsm` goes to the CSV text path. Local probe on Python 3.14 (2026-12-11): an `.xlsm` with an email column raised a CSV error, so the upload is refused with `FILE_TYPE_NOT_ALLOWED`; the same file as `.xlsx` gave 2 findings. Images use Python 3.12: Not verified. With `PII_SCAN_ON_UPLOAD=false` the `.xlsm` would be stored unscanned | probe run in a scratch folder, not in repo | Partial (fails closed by accident) |
| Zip / XML bomb | No uncompressed-size or entry-count limit before openpyxl | — | Missing |
| Path traversal | `safe_filename`; object key refuses `..`; local `get` checks the resolved path stays under the root | `routes_platform.py:116`; `platform_svc/src/platform_svc/common/store.py` (`key`, `get`) | Implemented |
| Test-oracle files | `_answer_key` path rejected | `routes_platform.py:117-118` | Implemented |
| Malware scan (cloud) | None in code or Terraform | — | Missing |
| Integrity | SHA-256 stored per upload | `routes_platform.py:126,140-146` | Implemented |

Fix (describe only): remove `.xlsm` from `accepts` and `EXTRACTORS`; check ZIP entry sizes before parsing; add a cloud malware scan (for example GuardDuty Malware Protection for S3 or a scan step) before a file is marked `clean`.

## 5. Debug, mock and demo paths (SEC-08)

| Item | Finding | Evidence |
|---|---|---|
| Mock LLM | Default `LLM_PROVIDER` is `mock`; no start-up refusal in code (planned only, `doc/flowDetails/llm_adapter_failover_flow.md` step 2) | `common/settings.py:49` |
| Stub auth | `AUTH_MODE` default `stub`; the value is not used in code, so stub login is the only mode | `settings.py:77`; grep `auth_mode`: only `settings.py` |
| Terraform guard | `check "demo_guardrails"` asks for `oidc` and non-mock in demo. Terraform `check` blocks warn and do not stop `apply`. Both `demo.tfvars` files set `llm_provider = "mock"` | `deployment/infra/aws/variables.tf:166-171`; `deployment/infra/aws/envs/demo.tfvars:21`; `deployment/infra/gcp/envs/demo.tfvars:22` |
| Demo users | Seeded only when `SEED_PASSWORD_*` is set; Terraform does not set them | `auth.py:94-101`; `aws/compute.tf:24-38` |
| API docs | On everywhere | `http.py:31-32` |

Status: **Missing**. Fix: refuse start-up when `APP_ENV` is not `local`/`dev` and `LLM_PROVIDER` or `LLM_FALLBACK_PROVIDER` is `mock`, or `AUTH_MODE` is `stub`; make the Terraform rule a `validation` (blocking) instead of a `check`.

## 6. Encryption (SEC-11, SEC-12)

| Path or store | AWS (Terraform) | GCP (Terraform) | Status |
|---|---|---|---|
| Browser to LB | HTTPS 443 with `ELBSecurityPolicy-TLS13-1-2-2021-06`; 80 redirects (`aws/alb.tf:28-55`) | Managed cert, HTTP redirect (`gcp/lb.tf:3,54-66`); no `ssl_policy` set, so Google's default policy applies (allows TLS below 1.2 per Google docs; Not verified) | Partial |
| LB to container | HTTP inside VPC (`aws/alb.tf:15`) | Google front end to Cloud Run (Google-managed) | Partial |
| App to Postgres | `DATABASE_URL` has no `sslmode=require` (`aws/data_stores.tf:99`) | Same (`gcp/data_stores.tf:80`); no `ssl_mode` on Cloud SQL | Partial (server defaults Not verified) |
| App to LLM | HTTPS endpoints from env | Same | Implemented (config-dependent) |
| Postgres at rest | `storage_encrypted = true`, AWS-managed key (`aws/data_stores.tf:77`) | Google default encryption | Implemented (no CMEK) |
| Backups at rest | RDS snapshots inherit instance encryption | Cloud SQL backups Google-encrypted | Implemented (no CMEK) |
| Object storage | SSE-S3 AES256 (`aws/data_stores.tf:41-49`); app also sends `ServerSideEncryption=AES256` (`store.py` `put`) | Google default encryption | Partial (no KMS; no deny-insecure-transport bucket policy) |
| Secrets | Secrets Manager (AWS-managed key) | Secret Manager, `replication { auto {} }` (`gcp/data_stores.tf:68-102`) — may replicate outside the chosen region | Partial |
| Local dev | SQLite `localOnly/control.db` and files in clear on laptop | — | Accepted for synthetic data only (proposal) |

## 7. Network exposure (SEC-13)

| Item | Finding | Evidence | Status |
|---|---|---|---|
| Public entry | Only ALB (AWS) / global LB (GCP) | `aws/alb.tf:3-10`; `gcp/compute.tf:72` (`INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER`) | Implemented |
| Containers | Private subnets, no public IP, SG from ALB only | `aws/compute.tf:188-192`; `aws/network.tf:198-217` | Implemented |
| Database | Not public; SG from containers only / private IP only | `aws/data_stores.tf:83`; `aws/network.tf:219-231`; `gcp/data_stores.tf:48-51` | Implemented |
| Cloud Run invoker | `allUsers` invoker, relying on ingress setting | `gcp/compute.tf:200-207` | Partial |
| Egress | All outbound allowed (`0.0.0.0/0`) via NAT; Cloud Run `PRIVATE_RANGES_ONLY` sends public traffic direct | `aws/network.tf:211-216`; `gcp/compute.tf:88` | Missing (no allow-list) |
| WAF | None | — | Missing |
| Service-to-service | No internal HTTP calls; shared DB (IAM-12 N/A for HTTP) | grep, see threat model section 2 | Implemented (by design) |

## 8. Container hardening (SEC-15)

| Check | API images | Frontend image | Status |
|---|---|---|---|
| Minimal base | `python:3.12-slim-bookworm`, multi-stage (`platform_svc/Dockerfile:5,12`) | `nginx:1.27-alpine`, build in `node:20-bookworm-slim` (`frontend_svc/Dockerfile`) | Implemented |
| Non-root | `USER app` uid 10001 (`platform_svc/Dockerfile:21-33`; same in strategy and optimization) | No `USER`; stock nginx master runs as root | Partial |
| Pinned digest | Tags only, no `@sha256:` | Tags only | Missing |
| Secrets in image | `.dockerignore` excludes `.env`, `localOnly`, fixtures, `_answer_key*` | Same | Implemented |
| Scan | ECR `scan_on_push = true` (`aws/data_stores.tf:23-25`); none in CI; GCP Artifact Registry scanning not configured | — | Partial |
| Read-only root FS | Not set in task definitions | — | Missing |
| Health check | `/health` (`Dockerfile` HEALTHCHECK) | `/` | Implemented. Note: ALB target group checks `/api/<svc>/v1/health` (`aws/alb.tf:22`), a path the code does not serve (`http.py:58`) |

## 9. Cloud baseline (SEC-20)

- No CloudTrail, GuardDuty, Config, VPC flow logs or Security Command Center settings in Terraform (grep `cloudtrail|guardduty|flow_log`: none). `doc/deployment/10_cloud_deployment_plan.md` section 8 says "CloudTrail on"; not in IaC.
- Terraform role is `AdministratorAccess` (AWS) / `roles/owner` (GCP) for V1 (`aws/variables.tf` `terraform_policy_arn`; `gcp/variables.tf:130-134`).
- No IaC scanner in `.github/workflows/infra.yml`. Not verified in detail.

## 10. Config drift between Terraform and code (affects SEC-08, SEC-09, BCP)

| Terraform sets | Code reads | Effect (Not verified at runtime) |
|---|---|---|
| `OBJECT_STORE_BUCKET` (`aws/compute.tf:33`, `gcp/compute.tf:16`) | `OBJECT_STORE_BASE_URI` (`settings.py:41`) | Files go to container disk `localOnly`, lost on restart |
| `LLM_API_KEY_REF` (`aws/compute.tf:31`) | `LLM_API_KEY`, `OPENROUTER_API_KEY` (`settings.py:56-58`); no `*_REF` resolver | LLM key never reaches the app; calls fail `LLM_NOT_CONFIGURED` |
| `llm_provider` allowed: mock, dentsu_gpt, bedrock, azure_openai (`aws/variables.tf:155`) | Code providers: mock, bedrock, dentsu_gpt, gcp_vertex, openrouter (`llm/core.py` `make_provider`) | `azure_openai` would fail; `openrouter`/`gcp_vertex` cannot be set by Terraform |
| ALB health `/api/<svc>/v1/health` | `/health` | Targets unhealthy |

## Gaps and open actions

- Missing outright: SEC-08, SEC-14, SEC-16, SEC-17, SEC-20.
- Highest-impact fixes: Excel escaping; `.xlsm` rejection and zip limits; start-up refusal of mock/stub; egress allow-list; CSP/HSTS; config drift in section 10.
- No header scan, TLS scan or container scan report was produced for this draft.
- InfoSec review needed before any status here is treated as final.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Security lead (InfoSec) | | | |
| Engineering lead | | | |
| Product owner | | | |
