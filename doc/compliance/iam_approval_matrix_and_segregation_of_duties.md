# Approval matrix and segregation of duties

Status: Draft (added 2026-12-11)
Checklist items covered: IAM-10 (admin approval powers), IAM-11; supports AIG-14
Owner role: Product owner (rules); Security lead (control design)

## 1. Designed rules (documents)

- `doc/governance/11_governance_guardrails.md` section 3: V1 default approval matrix by budget band (up to 25,000: campaign_manager; 25,000-100,000: media_director; over 100,000 or channel add/remove: client_lead + media_director, two `approvals` rows). "Requester cannot approve own change." Decision D-018 is `Proposed`.
- `doc/governance/13_hitl_pushback_approval.md` section 5: approver cannot be the requester "(checked in the service)"; approve button enabled only after the evidence panel is opened; reject with a note; pending/approved/rejected states.
- `doc/governance/12_compliance_privacy_security.md` section 5.1: separation of duties "enforced in approval service".

## 2. What the code does today (verified 2026-12-11)

Route: `POST /api/<strategy|optimization>/v1/runs/{run_id}/approval` (`platform_svc/src/platform_svc/services/plan_runs.py:458-503`).

| Question | Answer today | Evidence |
|---|---|---|
| Who may approve? | Any signed-in user whose active environment is the run's environment: end user, client admin or super-admin | Dependency is `current_principal`, not a role check (`plan_runs.py:459`) |
| Can the run creator approve their own run? | **Yes.** `runs.created_by` is stored (`plan_runs.py:333-337`) but never compared with the approver | `plan_runs.py:458-478` |
| Can a super-admin approve in any tenant? | Yes, after switching environment (switch is audited) | `api/routes_platform.py:61-68`; `services/auth.py:156-166` |
| How many approvals? | One. A second call returns 409 "already approved" | `plan_runs.py:465-466` |
| Budget threshold? | None. Amount is not checked against any approver level | `plan_runs.py:458-503` |
| Reject decision? | Not supported; `decision` must be `approve` | `platform_svc/src/platform_svc/models/requests.py` `ApprovalIn` |
| Stale or invalid plan? | Refused: version must be current (409 `STALE_PLAN_VERSION`) and valid | `plan_runs.py:467-470,521-527` |
| Evidence viewed first? | UI: approve button enabled after the preview loads (`frontend_svc/src/components/ApproveModal.jsx:120`). API: no `evidence_viewed` field | `ApproveModal.jsx`; `ApprovalIn` |
| What is recorded? | `approvals` row (approver user id, plan version, `plan_sha256`, comment, time); audit `plan_approved` and `export_created`; trace links | `plan_runs.py:474-489` |
| Effect | Unlocks the Excel export. Nothing is sent to DV360 or any platform | `plan_runs.py:479-484,505-516` |
| Side effect (optimization) | Adds one optimization memory row, including the planner's chat messages as notes | `optimization_svc/src/optimization_svc/api/routes.py:39-52` |

Conclusion: the documented segregation-of-duties rule is **not implemented** in V1. Approval today is a single, self-service sign-off that unlocks the export.

## 3. Proposed rule (for product owner decision — not implemented)

| # | Rule | Config proposal (env var names) | Default proposal |
|---|---|---|---|
| R1 | Approver must not be the run creator | `APPROVAL_ALLOW_SELF` | `false` |
| R2 | Only named roles may approve | `APPROVAL_ROLES` | V1: `admin` (client admin of the tenant); later map to campaign_manager / media_director |
| R3 | Second approver above a budget amount | `APPROVAL_SECOND_APPROVER_ABOVE` (amount in plan currency) | 100,000 (matches doc 11 band) |
| R4 | Which amount is compared | Strategy: plan `budget.total`. Optimization: sum of absolute budget moves in the proposal | To confirm |
| R5 | Super-admin may not approve client plans unless break-glass | `APPROVAL_SUPERADMIN_ALLOWED` | `false` |
| R6 | Reject with reason code | `decision` in `approve`, `reject` | — |
| R7 | API requires evidence viewed | `evidence_viewed=true` in body | — |

Expected errors when a rule fails: 403 `FORBIDDEN` (self-approval, wrong role) or 409 `STATE_CONFLICT` (waiting for second approver), each with an `audit_events` row.

Proposed matrix (V1 roles):

| Change | Amount (from R4) | Approver(s) | Self-approval |
|---|---|---|---|
| Strategy plan or optimization proposal | ≤ `APPROVAL_SECOND_APPROVER_ABOVE` | One client admin of the tenant (not the creator) | Not allowed |
| Same | > `APPROVAL_SECOND_APPROVER_ABOVE` | Two different approvers: client admin + client lead (role to add) | Not allowed |
| Any plan by a super-admin | Any | Client admin of the tenant | Not allowed |

## 4. Decisions needed (product owner)

1. Accept R1-R7, or keep V1 single approval for the hackathon demo as a recorded accepted risk.
2. The threshold amount and currency handling (R3, R4).
3. Whether planners (end users) may approve at all.
4. Add a row to `doc/decisions/decision_log.md` and a question to `doc/questions/domain_expert_questions.csv` (not done here: this change adds files only).

## Gaps and open actions

- Self-approval possible; no role restriction; no threshold; no reject path; no API-side evidence gate.
- No test "planner approves own run → 403" (listed in doc 13 section 9, not present).
- Docs 11, 12 and 13 describe controls the code does not have; they should be marked as planned or the code brought in line (after approval).

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Product owner | | | |
| Security lead (InfoSec) | | | |
| Client representative (per tenant) | | | |
