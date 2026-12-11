# Security incident response plan (draft)

Status: Draft (added 2026-12-11)
Checklist items covered: SEC-19
Owner role: Security lead (incident process owner); Product owner (business decisions)

## 1. Purpose and scope

- How the team handles a security or privacy incident in the Media Strategy & Optimization Engine: local demo, `dev` and `demo` cloud environments, and later production.
- Extends `doc/governance/12_compliance_privacy_security.md` section 8 (severity S1 to S3, incident records in `doc/incidentAnalysis/`).
- This is a draft. Contacts, notice duties and timelines must be confirmed by InfoSec, Legal and the client contracts.

## 2. Roles

| Role | Responsibility | Named person |
|---|---|---|
| Incident commander | Runs the response, decides severity, keeps the timeline | (blank) |
| Security lead (InfoSec) | Containment, forensics, evidence custody | (blank) |
| Engineering on-call | Stops services, rotates keys, restores data | (blank) |
| Product owner | Business impact, client communication approval | (blank) |
| Data protection officer / Legal | Regulator and data-subject notice decisions | (blank) |
| Client account lead (per tenant: Nike, Target) | Client notice and liaison | (blank) |
| LLM vendor contact | Provider-side investigation (OpenRouter, Dentsu GPT gateway, cloud) | (blank) |

## 3. Severity levels

| Level | Definition (examples) | First response | Update cadence |
|---|---|---|---|
| S1 Critical | Client or personal data exposed (cross-tenant read, leaked bucket, key used by a third party); a wrong change applied to a live campaign | Within 1 hour | Every 2 hours |
| S2 High | Service down for a client demo or pilot; credential exposure without evidence of use; PII stored despite the gate | Within 4 hours | Twice a day |
| S3 Medium | Wrong recommendation found in review; failed login bursts; LLM provider misuse alert | Next working day | Daily |
| S4 Low | Policy deviation without data impact (for example a scan finding) | Planned work | Weekly |

S1 to S3 follow doc 12 section 8. S4 is added here (proposal).

## 4. Response steps

| Step | Action | Product-specific how-to |
|---|---|---|
| 1 Detect | Alert, user report, admin view, log review | Admin tabs AI Ops and Governance (`GET /api/platform/v1/admin/ai-ops`, `/admin/governance`); CloudWatch / Cloud Logging JSON lines (`log_event`) |
| 2 Triage | Set severity; open record `doc/incidentAnalysis/YYYY-MM-DD_<slug>.md` | Note IST time of detection |
| 3 Contain | Stop the harm | Stop new AI runs: today there is no `AI_RUNS_ENABLED` switch in code (documented in `doc/governance/11_governance_guardrails.md` G-20, not implemented). Use: scale the API services to 0 (ECS `desired_count` / Cloud Run), or stop locally with `stop.bat`. Disable a user: set `users.is_active = false` (no API route exists; `principal_from_token` refuses inactive users, `platform_svc/src/platform_svc/services/auth.py:141-142`). Revoke sessions: delete rows from `sessions` |
| 4 Preserve evidence | Before any clean-up (section 5) | DB snapshot; copy of object-store prefix |
| 5 Eradicate | Remove cause | Rotate keys (`deployment/runbooks/rotate-secret.md`); remove bad files; patch |
| 6 Recover | Restore service | `deployment/runbooks/restore-from-backup.md`; `deployment/runbooks/rollback.md` |
| 7 Notify | Per section 6 | Product owner approves client text |
| 8 Learn | Post-incident review within 5 working days | Add decision rows and fixes; update this plan |

## 5. Evidence handling

| Source | What it shows | How to preserve |
|---|---|---|
| `audit_events` | Who did what: login, login_failed, environment_switched, upload_stored, pii_blocked, run_started, chat_turn, plan_approved, export_downloaded, user_created | Export rows for the time window to CSV; record SHA-256 of the file |
| `llm_calls` | Provider, model, status, error code, prompt hash, prompt and answer file paths, fallback flag | Export rows; copy referenced prompt/answer files |
| `uploads`, `approvals`, `sessions`, `runs` | File hashes, PII status, approver and `plan_sha256`, active sessions | Export rows |
| Object storage `<env>/<service>/input|output/` | Uploaded files, plans, prompts, answers, exports | Copy prefix to an evidence location; keep S3/GCS versions |
| Service logs | One JSON line per event; request ids | Export log group for the window |
| Database | Full state | RDS snapshot / Cloud SQL backup on demand; local: copy `localOnly/control.db` while services are stopped |

Rules: record who collected what and when (IST); hash every export; keep evidence read-only; never paste secrets or personal data into tickets or chat. Note: `audit_events` is an ordinary table without tamper protection; copy it early.

Chain of custody (blank):

| Item | Collected by | Date and time (IST) | SHA-256 | Stored at |
|---|---|---|---|---|
| | | | | |

## 6. Notice timelines (pointers — Legal to verify)

| Regime | Duty (summary) | Timeline to verify |
|---|---|---|
| GDPR Art. 33 | Controller notifies the supervisory authority of a personal data breach | Within 72 hours of becoming aware |
| GDPR Art. 33(2) / 28 | Processor notifies the controller (the client) | "Without undue delay"; contract may set hours |
| GDPR Art. 34 | Notify data subjects when risk is high | Without undue delay |
| India CERT-In Directions (April 2022) | Report listed cyber incidents to CERT-In | Within 6 hours of noticing |
| India DPDP Act 2023 and Rules | Notify the Data Protection Board and affected persons | Initial notice without delay; detailed report timeline per Rules (verify, commonly cited as 72 hours) |
| Client contracts (Nike, Target) | Contractual breach notice | To confirm from each contract |
| LLM vendors and cloud | Vendor notice to us | See `doc/compliance/vendor_register_and_due_diligence.md` |

V1 uses synthetic data only. Regulator duties apply once real client or personal data is processed; the client contract notice still applies to any security incident affecting a client environment.

## 7. Contacts (blank)

| Contact | Organisation | Channel | Out of hours |
|---|---|---|---|
| InfoSec incident desk | | | |
| DPO / Legal | | | |
| Nike account lead | | | |
| Target account lead | | | |
| OpenRouter support | | | |
| Dentsu GPT gateway owner | | | |
| AWS support | | | |
| Google Cloud support | | | |
| CERT-In (if in scope) | | | |

## 8. Tabletop exercise record (blank)

Suggested scenarios: (1) a planner of one tenant sees the other tenant's run; (2) the LLM key appears in a public repository; (3) a file with customer emails was stored because the PII scan was off.

| Date (IST) | Scenario | Participants | Findings | Actions and owners |
|---|---|---|---|---|
| | | | | |

## Gaps and open actions

- No contacts named; no tabletop run.
- No kill switch in code (`AI_RUNS_ENABLED` documented only); no user-disable API.
- No alerting rules (failed-login bursts, cross-tenant 404 spikes, cost spikes).
- `audit_events` not tamper-evident.
- Notice timelines are pointers; Legal must confirm.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Security lead (InfoSec) | | | |
| DPO / Legal | | | |
| Product owner | | | |
