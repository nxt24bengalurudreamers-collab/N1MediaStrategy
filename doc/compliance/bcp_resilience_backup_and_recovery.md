# Business continuity: resilience, backup and recovery

Status: Draft (added 2026-12-11)
Checklist items covered: BCP-01, BCP-02, BCP-03, BCP-04, BCP-05, BCP-06, BCP-07, BCP-08, BCP-09, BCP-10
Owner role: Engineering lead (technical recovery); Product owner (targets and manual fallback)

## 1. Proposed recovery targets (BCP-01 — for agreement)

| Environment | Proposed RTO | Proposed RPO | Basis |
|---|---|---|---|
| Local demo (laptop) | 1 hour (re-install and re-seed) | Loss of local runs accepted (synthetic data) | `start.bat`, seed from env vars |
| `dev` cloud | 1 working day | 24 hours | Single-zone, backups as below |
| `demo` / pilot cloud | 4 hours | 15 minutes | Managed DB point-in-time recovery |
| Production (future) | To agree with the business | To agree | Multi-zone required (BCP-05) |

None of these is agreed. The product owner and the business must confirm.

## 2. Backup design per Terraform (BCP-02, BCP-03)

| Item | AWS (`deployment/infra/aws`) | GCP (`deployment/infra/gcp`) | Gap |
|---|---|---|---|
| Postgres automated backups | `backup_retention_period = 7` (`data_stores.tf:85`); RDS automated backups give point-in-time restore inside the retention window | `backup_configuration { enabled = true, point_in_time_recovery_enabled = true }` (`data_stores.tf:43-46`); retention not set (provider default) | Retention not agreed; no backup of local SQLite `localOnly/control.db` |
| Backup encryption | Inherits `storage_encrypted = true` (`data_stores.tf:77`), AWS-managed key | Google default encryption | No customer-managed key |
| Backup region | Same region as the instance (RDS default) | No `backup_configuration.location`; per Google docs the default is the multi-region nearest the instance — Not verified; may leave the legal region | Set location explicitly if residency requires (BCP-03) |
| Deletion safety | `deletion_protection = var.db_deletion_protection` (demo `true`, dev `false`); `skip_final_snapshot = !var.db_deletion_protection` (`data_stores.tf:87-89`) — dev is destroyed without a final snapshot | `deletion_protection` same variable | Accepted for dev only (proposal) |
| Object storage versioning | S3 versioning `Enabled` (`data_stores.tf:33-39`) | GCS `versioning { enabled = true }` (`data_stores.tf:20-22`) | No lifecycle rule for old versions; no replication |
| Object storage actually used by the app | Terraform sets `OBJECT_STORE_BUCKET` (`compute.tf:33`); the app reads `OBJECT_STORE_BASE_URI` (`platform_svc/src/platform_svc/common/settings.py:41`) | Same (`compute.tf:16`) | **As configured, cloud containers would write uploads, plans and prompts to container disk, lost on restart, and the versioned bucket protects nothing.** Not verified at runtime; fix before pilot |
| Terraform state | Bucket with versioning and encryption, created by hand (`deployment/runbooks/first-apply.md`) | Same | — |
| Secrets | Secrets Manager `recovery_window_in_days = 7` (`data_stores.tf:92-111`) | Secret Manager versions | — |

## 3. Availability (BCP-05)

| Item | AWS | GCP |
|---|---|---|
| Database | `multi_az = false` (`data_stores.tf:84`) | `availability_type = "ZONAL"` (`data_stores.tf:40`) |
| Services | Two private subnets in two AZs (`network.tf:107-114`); `desired_count` 2 in demo, 1 in dev (`envs/*.tfvars`) | Cloud Run regional; `min_instances` 1 / `max_instances` 4 in demo |
| NAT | `single_nat_gateway` option (one NAT = one AZ dependency) | N/A |
| Deploy safety | ECS circuit breaker with rollback (`compute.tf:200-203`) | Traffic stays on previous revision (`deployment/runbooks/rollback.md`) |

Status: not multi-zone for the database in either cloud. `doc/deployment/10_cloud_deployment_plan.md` section 11 excludes DR for V1.

## 4. LLM outage and graceful degradation (BCP-06, BCP-07)

| Behaviour | Evidence | Status |
|---|---|---|
| Retries on timeout, 429, 5xx with back-off | `platform_svc/src/platform_svc/llm/core.py` `call_llm` | Implemented |
| Fallback provider by config, labelled `fallback=true` | `LLM_FALLBACK_PROVIDER` (`settings.py:50`); tests `platform_svc/tests/test_platform.py:121`, `platform_svc/tests/test_openrouter.py:125` | Implemented; no live failover test |
| Fallback to `mock` | Allowed by config; mock output is canned, not analysis. Local DB shows mock fallback on some strategy calls (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md`) | Risk: must never be the fallback outside dev |
| Run fails cleanly on LLM failure | Stage `calling_llm` marked failed; run `failed` with `LLM_TIMEOUT`/`LLM_PROVIDER_ERROR`; audit `run_failed` (`services/plan_runs.py:230-235`) | Implemented |
| Chat on LLM failure | 502 "the model did not answer; the plan is unchanged" (`optimization_svc/src/optimization_svc/services/chat.py:48`; `strategy_svc/src/strategy_svc/services/chat.py:59`) | Implemented |
| Data checks, pivots and KPIs without LLM | Optimization saves pivots and analysis before the LLM stage (`optimization_svc/src/optimization_svc/services/pipeline.py:244,284`); readable via `/runs/{id}/pivots` and `/analysis` | Partial: UI display for a failed run Not verified; strategy service Not verified |
| Degraded-mode banner in UI | No provider-down message found | Missing |

## 5. Run failure and retry (BCP-08)

| Case | Behaviour | Evidence |
|---|---|---|
| Pipeline error | Run `failed` or `needs_review` with code and message; stage marked | `plan_runs.py:223-250` |
| Process stops mid-run | Runs execute in daemon threads (`plan_runs.py:250`); on next start the service marks all `queued`/`running` runs of that service `failed` with `INTERRUPTED` and the message "run it again from the upload" | `plan_runs.py:533-547`; `strategy_svc/src/strategy_svc/main.py`; `optimization_svc/src/optimization_svc/main.py` |
| Resume | Not supported | — |
| Retry | Start a new run with the same `upload_id` (`POST /runs`); the upload is reused | `plan_runs.py:309-324` |
| Multi-instance risk | With 2+ tasks (demo `desired_count = 2`), a restart of one task marks runs that are still running on the other task as `INTERRUPTED` | Inference from `plan_runs.py:539-543` (no instance filter); Not verified by test |

## 6. Rebuild from infrastructure code (BCP-09)

- Terraform for both clouds and pipelines exist: `deployment/infra/aws`, `deployment/infra/gcp`, `.github/workflows/infra.yml`, `deploy-dev.yml`, `deploy-demo.yml`, `deployment/pipelines/*.sh`; first build steps in `deployment/runbooks/first-apply.md`.
- No environment has been built yet; no rebuild record.
- Blockers found: CI gate G1 requires `deployment/scripts/pack_checks.py` (`deployment/pipelines/test.sh`), which is not in the repository (only `deployment/scripts/README.md` is tracked); config drift listed in `doc/compliance/security_controls_assessment_v1.md` section 10 (object store, LLM key, health path, provider list).

Rebuild test record (blank):

| Date (IST) | Cloud / env | Started from | Duration | Data restored from | Smoke test | Issues | Tester |
|---|---|---|---|---|---|---|---|
| | | | | | | | |

## 7. Restore test (BCP-04)

Procedure: `deployment/runbooks/restore-from-backup.md`. Proposed frequency: quarterly in `demo`, before each pilot go-live.

Restore test record (blank):

| Date (IST) | Env | Restore point (UTC and IST) | Time to restore | Rows checked (runs, approvals, audit_events) | Objects checked | Result | Tester | Reviewer |
|---|---|---|---|---|---|---|---|---|
| | | | | | | | | |

## 8. Manual fallback for planners (BCP-10, draft)

When the tool is down for more than the agreed RTO:

1. Planners keep working from the source files they already have: the media brief (`.xlsx`) and DV360 reports / SDF exports.
2. Strategy: build the plan in the client's Excel plan template; apply the channel-mix priors and guardrails from the playbook (`platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx`) by hand.
3. Optimization: compute pacing % (spend to date ÷ planned spend to date) and KPI index (actual ÷ target) in Excel from the DV360 daily report; apply the same thresholds as the tool (`PACING_BAND_LOW_PCT` 90, `PACING_BAND_HIGH_PCT` 110, `KPI_GOOD_INDEX` 0.95, `MAX_STEP_SIZE_PCT` 20 — defaults in `settings.py:83-89`).
4. Approval: the same human approver signs off by email; keep the email and the file with a SHA-256 in the campaign folder.
5. Changes in DV360 are always made by a person (as in normal operation).
6. After recovery, record manual decisions in the incident record; do not back-fill them as AI outputs.

## Gaps and open actions

- BCP-01: targets not agreed.
- BCP-02/03: object store env name mismatch; Cloud SQL backup location not pinned; no local DB backup.
- BCP-04: no restore test done.
- BCP-05: single-zone DB in both clouds.
- BCP-06/07: no live failover test; no degraded-mode UI message; mock may be configured as fallback.
- BCP-08: no resume; multi-instance `INTERRUPTED` sweep risk.
- BCP-09: never rebuilt; CI G1 blocked by missing `pack_checks.py`.
- BCP-10: manual process not reviewed by planners.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Product owner | | | |
| Engineering lead | | | |
| Business continuity owner | | | |
