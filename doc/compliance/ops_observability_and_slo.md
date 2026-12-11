# Observability, SLOs and support model

Status: Draft (added 2026-12-11)
Checklist items covered: OBS-01 to OBS-11
Owner role: Operations / SRE lead (with the engineering lead)

Section 1 is what exists today (verified in code). Sections 2 to 5 are proposals: nothing there is built or agreed.

## 1. What exists today

| ID | Area | Status | Evidence | Gap |
|---|---|---|---|---|
| OBS-01 | Structured logs | Partial | `log_event` writes one JSON line to stdout with `ts` (UTC) and `event` (`platform_svc/src/platform_svc/common/helpers.py:40-52`). Events: `service_started`, `unhandled_exception` (type only), `llm_attempt_failed`, `llm_call` (provider, status, `latency_ms`, error code), `stage_done`, `run_status`, `plan_version_saved`, `audit`, `login`, `bootstrap`, `runs_recovered` | No `service`, `level` or `request_id` on most lines; no per-stage `latency_ms`; tenant present as `environment_id` on run lines only. Stage timings are in `runs.stages_json` instead |
| OBS-02 | Central log store | Partial (designed) | AWS: CloudWatch log group per service, `log_retention_days` default 30 (`deployment/infra/aws/compute.tf:121-131`, `variables.tf:108-111`). GCP: Cloud Run stdout (default Cloud Logging) | Not deployed; access control on logs Not verified; retention not agreed |
| OBS-03 | Metrics | Partial | Admin analytics: runs by status and service, approvals, LLM calls, errors, fallbacks, average latency, feedback (`platform_svc/src/platform_svc/api/routes_platform.py:176-201`) | No request rate, p50/p95, tokens or cost; no metrics endpoint or dashboard |
| OBS-04 | Distributed tracing | Missing | `trace_id` per run in DB only; no OpenTelemetry in code (design in `doc/governance/14_traceability_explainability_observability.md` s.5.3) | — |
| OBS-05 | Health and readiness | Partial | `GET /health` on every API container returns service, status, `app_env`, provider (`platform_svc/src/platform_svc/api/http.py:58-62`); Docker `HEALTHCHECK` calls it (`platform_svc/Dockerfile:36-37`, same in strategy and optimization). Tests: `strategy_svc/tests/test_strategy_api.py::test_health_reports_the_strategy_service`, `platform_svc/tests/test_platform.py::test_health_and_login_on_the_platform_app` | No readiness check (DB, store, provider). **Possible mismatch**: AWS target group checks `/api/<svc>/v1/health` (`deployment/infra/aws/alb.tf:21-23`) but the apps serve `/health` only. Not verified in a deployed environment |
| OBS-06 | Timeouts and retries from env | Partial | `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` (`platform_svc/src/platform_svc/common/settings.py:69-70`); OpenRouter client uses the timeout (`platform_svc/src/platform_svc/llm/openrouter.py:64`) | SQLite timeout fixed at 30 s in code (`platform_svc/src/platform_svc/common/db.py:41`); no env timeout or retry for PostgreSQL or the object store |
| OBS-07 | Alerts | Missing | No alarm resources in `deployment/infra/aws` or `deployment/infra/gcp` | — |
| OBS-08 | SLOs | Missing | None agreed | Proposal in section 3 |
| OBS-09 | AI Ops view | Partial | Admin AI ops: per call provider, model, prompt version, status, error code, latency, chars, fallback; error code counts (`routes_platform.py:204-216`); UI `frontend_svc/src/components/AdminAiOps.jsx` | No tokens, cost, approval rate or pushback reasons; one environment at a time |
| OBS-10 | Runbooks | Partial | `deployment/runbooks/`: `first-apply.md`, `rollback.md`, `rotate-secret.md` | No runbook for LLM timeout, provider outage, DB down, failed upload, failed export |
| OBS-11 | Support model | Missing | — | Template in section 5 |

## 2. Proposed metrics catalogue

| Metric | Type | Labels | Source (proposed) |
|---|---|---|---|
| `http_requests_total` | counter | service, route, status | request middleware (`http.py`) |
| `http_request_duration_seconds` | histogram | service, route | request middleware |
| `run_total` | counter | service, status, tenant | `run_status` log / `runs` table |
| `run_duration_seconds` | histogram | service, status | `runs.created_at` to final status |
| `llm_calls_total` | counter | provider, model, purpose, status, fallback | `llm_calls` |
| `llm_latency_seconds` | histogram | provider, model, purpose | `llm_calls.latency_ms` |
| `llm_tokens_total` | counter | provider, model, direction, tenant | adapter `usage` (not stored today) |
| `llm_cost_usd_total` | counter | provider, model, tenant | tokens x price (see `doc/compliance/ops_llm_cost_model.md`) |
| `pii_blocks_total` | counter | tenant, kind | `pii_blocked` audit rows |
| `guardrail_fail_total` | counter | metric, service | plan `guardrails[].status` |
| `needs_review_total` | counter | service, code | `run_needs_review` audit rows |
| `approval_rate` | gauge | service, tenant | approvals / succeeded runs |

## 3. Proposed SLOs (for agreement)

| SLO | Target (proposal) | Window | Measured from |
|---|---|---|---|
| API availability (`/health` and authenticated GETs) | 99.0% in pilot | 30 days | load balancer checks |
| Strategy run completion (upload to `succeeded`/`needs_review`) | 95% within 5 minutes | 30 days | `runs` table |
| Optimization run completion | 95% within 3 minutes | 30 days | `runs` table |
| Run failure rate (`failed`, excluding user input errors) | below 5% | 7 days | `runs.error_code` |
| Chat answer time | 95% within 90 seconds | 7 days | `llm_calls.latency_ms`, purpose `*_chat` |

Basis: demo latencies of 8.7 to 51 s per OpenRouter call and 5 calls per strategy run (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md`). Error budget = 1 minus target; spending more than half in a week pauses prompt or model changes.

## 4. Proposed alert rules

| Alert | Condition (proposal) | Severity | Route |
|---|---|---|---|
| Error spike | 5xx rate above 5% for 10 minutes | High | on-call engineer |
| LLM provider failure | `llm_calls.status = error` above 20% of calls in 15 minutes, or 3 `LLM_TIMEOUT` in a row | High | on-call engineer |
| Fallback in use | any `fallback = true` call in production | Medium | engineering lead |
| Guardrail failures | more than 3 plans with a failing guardrail in a day for one tenant | Medium | governance officer |
| PII-block spike | more than 5 `pii_blocked` in an hour for one tenant | Medium | privacy lead |
| Cost anomaly | daily LLM cost above 2x the 7-day average, or 80% of a tenant cap | Medium | product owner |
| Health check failing | target unhealthy for 5 minutes | High | on-call engineer |

## 5. Support and escalation model (template)

| Field | Value |
|---|---|
| Support hours | (to agree, for example 09:00 to 18:00 IST, working days) |
| First line | (team / contact) |
| Second line | Engineering on-call (name, rota) |
| Third line | LLM provider and cloud provider support (contract ids) |

| Severity | Example | Response | Update cadence |
|---|---|---|---|
| S1 | All runs fail; data leak suspected | 30 min | hourly |
| S2 | One service or one tenant down; provider outage | 2 h | every 4 h |
| S3 | Wrong output in one run; slow runs | 1 working day | daily |
| S4 | Question, cosmetic issue | 3 working days | on change |

Escalation path: first line, then engineering on-call, then engineering lead, then product owner; a suspected data or privacy incident goes to the privacy lead at once.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Operations / SRE lead | | | |
| Product owner | | | |

## Gaps and open actions

1. Fix or confirm the health path used by the AWS load balancer (section 1, OBS-05).
2. Add `service`, `level`, `request_id` and `latency_ms` to every log line.
3. Store tokens per call, then build the metrics and alerts above.
4. Write the five missing runbooks (OBS-10).
5. SLO targets, support hours and contacts need owner agreement.
