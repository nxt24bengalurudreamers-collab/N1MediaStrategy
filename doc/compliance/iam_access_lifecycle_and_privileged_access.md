# Access lifecycle and privileged access

Status: Draft (added 2026-12-11)
Checklist items covered: IAM-01, IAM-02, IAM-07, IAM-08, IAM-09, IAM-10, IAM-11 (pointer), IAM-13
Owner role: Security lead (policy); Product owner (access approvals for client environments)

## 1. What is in place today (V1, stub auth)

| Item | Setting or behaviour | Evidence | Checklist |
|---|---|---|---|
| User store | Local `users` table; roles `admin`, `end_user`; `environment_id` NULL = super-admin | `platform_svc/src/platform_svc/services/auth.py:189-206` | IAM-01 |
| Password hashing | PBKDF2-SHA256, `AUTH_PBKDF2_ITERATIONS` default 310000, 16-byte salt | `auth.py:24-38`; `common/settings.py:78` | IAM-02 |
| Password length | Minimum 12 characters on creation | `auth.py:195-196` | IAM-02 |
| Seed passwords | From env vars `SEED_PASSWORD_*` only; file holds names | `auth.py:94-101`; `platform_svc/config/seed_users.json` | IAM-02 |
| Session lifetime | `SESSION_TTL_HOURS` default 8 (absolute) | `settings.py:79`; `auth.py:120` | IAM-07 |
| Idle timeout | None | — | IAM-07 |
| Token handling | Bearer header; token in browser `sessionStorage`; server keeps SHA-256 only | `frontend_svc/src/api/client.js:28,38,128`; `auth.py:41-42` | IAM-07 |
| Cookie flags | Not applicable (no cookies) | — | IAM-07 |
| Logout | Deletes the session row (server-side invalidation) | `auth.py:150-153` | IAM-07 |
| Failed logins | `LOGIN_MAX_FAILURES` default 5 in 10 minutes → 429 `RATE_LIMITED`; in memory, per process | `auth.py:59-74`; `settings.py:80` | IAM-08 |
| Failed-login record | `audit_events` action `login_failed` | `auth.py:116` | IAM-08 |
| Alert on lockout | None | — | IAM-08 |
| Deactivation | `is_active = false` blocks login and existing sessions | `auth.py:114,141-142` | IAM-09 |
| Deactivation / role change API | None (no route to disable, delete, change role or reset password) | `api/routes_platform.py` (only GET/POST `/admin/users`) | IAM-09 |
| Admin accounts | One generic super-admin `admin`; client admins `nike.admin`, `target.admin` | `seed_users.json` | IAM-10 |
| SSO / MFA | Not implemented. `AUTH_MODE` is read but never used | `settings.py:77`; grep `auth_mode` | IAM-01 |

## 2. Joiner, mover, leaver (draft procedure)

| Event | Trigger | Steps | Approver | Record |
|---|---|---|---|---|
| Joiner (planner) | Request from client account lead | 1. Confirm need and tenant. 2. Client admin creates end user in own env (`POST /api/platform/v1/admin/users`). 3. Share first password through an approved channel; user changes it (needs a change route — gap) | Client admin + client account lead | `audit_events` `user_created`; access request ticket |
| Joiner (admin) | Request from product owner | Super-admin creates the admin. Named account only | Product owner + Security lead | Same |
| Mover (changes client) | HR / account change | Today: disable old account, create a new one in the new env (no role/env change route) | Both client account leads | Ticket + audit rows |
| Leaver | HR leaver notice | Same day: set `is_active = false` and delete the user's `sessions` rows (DB action by engineering; gap: no API). Rotate any shared secret they knew | Product owner | Ticket; DB change log |
| Production (SSO) | IdP group change | Access follows IdP groups; leaver removed in IdP | IdP owner | IdP logs |

## 3. Quarterly access review (template)

Review date (IST): ______   Environment: ______   Reviewer: ______

| Username | Role | Environment | Active | Last login (from `audit_events`) | Still needed? (Y/N) | Action | Reviewer initials |
|---|---|---|---|---|---|---|---|
| | | | | | | | |

Query hints: list users with `GET /api/platform/v1/admin/users`; last login from `audit_events` where `action = 'login'`.

## 4. Privileged access and break-glass (draft)

| Rule | Proposal |
|---|---|
| Named admins | No shared admin accounts in pilot or production. Retire the generic `admin` account; give each super-admin a named account |
| Break-glass account | One sealed super-admin per environment; password in the company vault with two-person access |
| Use | Only when SSO is down or during an S1 incident (`doc/compliance/security_incident_response_plan.md`) |
| On use | Record reason, start and end time (IST) in the incident record; review all `audit_events` for that account within 1 working day; rotate the password after use |
| Test | Check the account works once per quarter; record below |

Break-glass use log (blank):

| Date (IST) | Environment | Used by | Reason | Reviewed by | Password rotated |
|---|---|---|---|---|---|
| | | | | | |

## 5. SSO and MFA plan for production (IAM-01, IAM-13)

| Step | Detail | Status |
|---|---|---|
| 1 | Choose IdP and protocol (OIDC) with InfoSec | Open |
| 2 | Map IdP groups to roles and environments (for example `mse-nike-planner` → `end_user`/`nike`) | Proposed |
| 3 | Validate ID token: issuer `OIDC_ISSUER_URL`, audience `OIDC_AUDIENCE` (Terraform already passes these, `deployment/infra/aws/compute.tf:27-29`) | Not implemented in code |
| 4 | MFA enforced by IdP conditional access | Open |
| 5 | Session TTL from config; idle timeout 30-60 minutes (doc 12 section 5.1 proposes 60) | Proposed |
| 6 | Disable stub login when `AUTH_MODE=oidc`; refuse start-up if `stub` outside dev | Not implemented |
| 7 | Cloud console: MFA for all humans, no root access keys, CloudTrail / Cloud Audit Logs on (IAM-13) | Not in Terraform; to verify with cloud team |
| 8 | CI uses OIDC federation, no static cloud keys | Implemented (`aws/ci_access.tf`, `gcp/ci_access.tf`) |

Note: Terraform's `demo_guardrails` check expects `AUTH_MODE=oidc` for demo (`deployment/infra/aws/variables.tf:166-171`), but the app has no OIDC code. Until it exists, a cloud demo has no working login path other than stub users, and Terraform does not seed them.

## Gaps and open actions

- IAM-01: no SSO/MFA; OIDC mode not implemented.
- IAM-02: checklist asks bcrypt/argon2; PBKDF2-SHA256 at 310k is used — needs a recorded decision.
- IAM-07: no idle timeout; token readable by scripts (no CSP).
- IAM-08: lockout not shared across processes; no alert.
- IAM-09: no API to disable users, change roles or reset passwords; no review done yet.
- IAM-10: generic `admin` account; no break-glass procedure in use.
- IAM-11: see `doc/compliance/iam_approval_matrix_and_segregation_of_duties.md`.
- IAM-13: cloud console controls not in IaC; not verified.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Security lead (InfoSec) | | | |
| Product owner | | | |
| Identity / IdP owner | | | |
