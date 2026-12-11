# Retention schedule, deletion and data subject rights procedure (proposal)

Status: Draft (added 2026-12-11)
Checklist items covered: PRV-16, PRV-17, LEG-16, LEG-17 (records part only)
Owner role: Governance officer (with Legal and Privacy / DPO)

Regulatory references (GDPR Art. 5(1)(e), 15-22; CCPA) are pointers, not legal advice. Every period below is a **proposal** pending Q-022 (`doc/questions/domain_expert_questions.csv`). Nothing here is approved.

## 1. Current state (code, 2026-12-11)

| Item | Fact | Evidence |
|---|---|---|
| Retention env vars | None exist | `*/.env.example`; grep of service code for retention |
| Automatic deletion | None. Only deletes: session row on logout; per-run rebuild of `strategy_brief_facts` and `optimization_analysis` | `platform_svc/src/platform_svc/services/auth.py` line 151; `strategy_svc/src/strategy_svc/ingest/brief_reader.py` line 17; `optimization_svc/src/optimization_svc/services/pipeline.py` line 114 |
| Expired sessions | Rejected by expiry; rows not purged | `sessions.expires_at` (`platform_svc/migrations/0001_v1.sql` lines 23-29) |
| Users | Can be deactivated (`is_active`); no delete route found | `platform_svc/src/platform_svc/api/routes_platform.py` lines 244-249 |
| Cloud | CloudWatch logs 30 days (`log_retention_days`); RDS backups 7 days; Cloud SQL backups with point-in-time recovery; S3 and GCS versioning on | `deployment/infra/aws/variables.tf` lines 108-111; `deployment/infra/aws/data_stores.tf` lines 33-37, 85; `deployment/infra/gcp/data_stores.tf` lines 20, 43-45 |
| Earlier design proposal | 12 months uploads; 24 months dataset rows, traces, LLM metadata, feedback; audit per company policy | `doc/governance/12_compliance_privacy_security.md` section 6 |

## 2. Proposed retention schedule

Proposed env var names follow the "config in env vars" rule. Periods count from run completion unless stated.

| Data class | Stores | Proposed period | Proposed env var | Deletion method |
|---|---|---|---|---|
| Uploaded files and campaign folder copies | Object store `<env>/<service>/input/...`; `uploads`, `optimization_inputs`, `optimization_input_files` | 12 months | `RETENTION_UPLOADS_DAYS=365` | Delete object (and old versions), then rows; keep an audit event with sha256 |
| Derived tables (KPI tables and rows, metric availability, run summary, brief facts) | `optimization_kpi_*`, `optimization_metric_availability`, `optimization_run_summary`, `strategy_brief_facts` | Same as uploads | follows `RETENTION_UPLOADS_DAYS` | Delete by run |
| Plans and exports (approved) | `plan_versions`, export files, `reasoning_traces` | 24 months, or contract term if longer (Legal) | `RETENTION_PLANS_DAYS=730` | Delete by run; keep approval row and hash |
| Plans never approved | same | 90 days | `RETENTION_UNAPPROVED_RUNS_DAYS=90` | Delete by run |
| Chat transcripts | `chat_messages` | 12 months | `RETENTION_CHAT_DAYS=365` | Delete by run |
| LLM artefacts (prompt and response files) | `llm_calls.prompt_uri`, `response_uri` files | 12 months | `RETENTION_LLM_ARTEFACTS_DAYS=365` | Delete files; keep `llm_calls` metadata and prompt sha256 |
| LLM call metadata | `llm_calls` | 24 months | `RETENTION_LLM_METADATA_DAYS=730` | Delete by run |
| Approvals | `approvals` | Legal to set (often the audit period) | `RETENTION_APPROVALS_DAYS` | Archive, then delete |
| Audit events | `audit_events`, `trace_links` | Legal to set (company policy) | `RETENTION_AUDIT_DAYS` | Archive to write-once storage; not deleted by the app |
| Optimization memory (pipeline rows) | `optimization_memory` | While the client contract runs, plus Legal period | `RETENTION_MEMORY_DAYS` | Delete by tenant; `planner_notes` cleared after 12 months |
| Feedback | `feedback_ratings` | 24 months | `RETENTION_FEEDBACK_DAYS=730` | Delete by run |
| Sessions | `sessions` | Purge 7 days after expiry | `RETENTION_SESSIONS_DAYS=7` | Delete rows |
| User accounts | `users` | Deactivate on leaving; delete 90 days later unless referenced by approvals or audit (then pseudonymise username) | `RETENTION_INACTIVE_USERS_DAYS=90` | Deactivate, then delete or pseudonymise |
| Application logs | stdout, CloudWatch or Cloud Logging | 30 days (current Terraform default) | `log_retention_days` (Terraform) | Platform expiry |
| Backups | RDS or Cloud SQL | 7 days (current) | Terraform | Platform expiry; deletions take effect in backups after the window |

## 3. Legal hold (LEG-16)

Proposal: a `legal_holds` record per tenant or run (not built). The deletion job skips held items and writes an audit event `retention_skipped_legal_hold`. Only the governance officer can set or lift a hold; both actions are audited.

## 4. Data subject rights (PRV-16)

| Data class | Rights apply? | How handled |
|---|---|---|
| DV360 delivery data, briefs, plans | Generally no: aggregated counts of ad events; no data subject can be identified (see `privacy_quasi_identifier_and_special_category_review.md`) | Record "not applicable, aggregated" in the request log; client is controller and handles its own end users |
| Change-history `Changed By` (staff e-mails) | Would apply, but the file is excluded and never stored in tables | Confirm the raw folder copy is deleted with the upload |
| Staff: users, sessions, audit, chat, approvals, feedback, `planner_notes` | Yes | Steps below |

**Procedure for a staff request (access, correction, deletion):**

1. Governance officer logs the request with date received (IST) and deadline (GDPR: one month; confirm local law).
2. Verify identity through the company identity process.
3. Locate: `users` by username → `user_id`; then `sessions`, `audit_events.actor_user_id` (and `login_failed` rows by typed username), `chat_messages.created_by`, `approvals.approved_by`, `feedback_ratings.created_by`, `optimization_memory.approved_by` and `planner_notes`, `trace_links.actor_user_id`.
4. Access: export these rows as a file for the requester.
5. Deletion: delete sessions and feedback; delete or pseudonymise chat and planner notes; keep approvals and audit rows where Legal requires them, replacing the username with a pseudonym if allowed.
6. Record the outcome as an audit event and reply in writing.

Runbook location (planned in `12_...` section 4.4): `deployment/runbooks/data-subject-request.md` (not written).

## 5. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | No retention env vars and no deletion job | PRV-17 Incomplete |
| 2 | Periods not set by Legal; no legal-hold process | LEG-16 Incomplete |
| 3 | Rights procedure drafted, not approved; no runbook; no user delete route | PRV-16 Partially complete |
| 4 | LEG-17 (liability) is covered in `legal_notices_and_terms_drafts.md`; here only the record-keeping aspect | See that file |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Governance officer | | | |
| Legal | | | |
| Privacy / DPO | | | |
