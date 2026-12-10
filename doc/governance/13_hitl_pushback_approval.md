# 13 — Review and Approval, Pushback and Approval

Status: **Proposal for Gate A.** Diagram: `doc/governance/recommendation_lifecycle.drawio`. Product requirement I-19: pushback and human approval before anything proceeds.

## 1. Principles

1. **Humans decide, the engine proposes.** No recommendation changes a live campaign without an approval recorded in `platform.approvals`.
2. **Pushback at every layer.** A reviewer can challenge what the engine observed, how it analysed, what it proposes, or why. Each challenge has a reason code and targets one layer.
3. **Re-run from the right layer.** A pushback on "observed" (wrong data) re-runs from ingest. On "analysed" (wrong calculation) it re-runs the analysis. On "proposed" or "justified" it re-runs the proposal step only.
4. **Everything is recorded.** Who, when, what, why, before and after (`audit_events`).
5. **Reversible internally, approved externally.** Internal drafts can be edited and withdrawn. Anything that would reach a client or a platform needs explicit approval.

## 2. Recommendation lifecycle (states)

| State | Meaning | Who moves it | Next |
|---|---|---|---|
| `draft` | Created by the engine; visible to planner | System | `pending_approval` (submit), `superseded` (new version) |
| `pending_approval` | Submitted; approval rows created by the matrix | Planner or campaign manager | `approved`, `rejected`, or back to `draft` via pushback |
| `approved` | All required approvals granted | Approver(s) | `applied_manually` (recorded by user after acting in the platform), `superseded` |
| `rejected` | Declined with note | Approver | `superseded` (after a new run) |
| `superseded` | Replaced by a newer version or run | System | Terminal |
| `applied_manually` | The user confirms the change was made in the ad platform; the engine records the fact and does not act | Planner | Terminal (monitoring continues in next run) |

Pushback is not a state of the recommendation. It is a record in `platform.pushbacks` with `status` `open` → `rerun_requested` → `resolved`. An open pushback blocks submission of the target until resolved or withdrawn.

## 3. Pushback reason codes (V1)

| Code | Meaning | Typical layer |
|---|---|---|
| `DATA_WRONG` | The data is wrong or incomplete | observed |
| `DATA_MISSING` | A needed source is missing | observed |
| `CALC_WRONG` | A calculation or threshold is wrong | analysed |
| `WRONG_SCOPE` | Wrong line items, channels or window | analysed |
| `CONSTRAINT_MISSED` | A brief constraint is not respected | proposed |
| `BUDGET_WRONG` | Budget or split is off | proposed |
| `NOT_FEASIBLE` | Not possible in the market or platform | proposed |
| `REASONING_WEAK` | Explanation does not support the proposal | justified |
| `ASSUMPTION_DISAGREE` | Assumption is not acceptable | justified |
| `RISK_UNDERSTATED` | Risks missing | justified |
| `OTHER` | Free text required | any |

## 4. Pushback flow (V1)

1. Reviewer opens a layer of an output in the trace viewer and selects "challenge".
2. Chooses reason code and writes a comment (required for `OTHER`).
3. System creates `pushbacks` row (`open`). If `FEATURE_PUSHBACK=true`, a re-run is queued from the layer chosen (`rerun_requested`).
4. The new run carries `parent_run_id` and the pushback id. The UI shows the old and new outputs side by side.
5. Reviewer accepts the new output (pushback `resolved`, with note) or pushes back again. A third pushback on the same target escalates to the media director (this document, section 4; the rule is proposed, to confirm with the product owner).

## 5. Approval flow (V1)

1. Planner submits a recommendation (`POST /recommendations/{id}/submit`). The approval matrix is evaluated: which roles must approve, and whether two approvals are needed.
2. `approvals` rows are created with status `pending`.
3. Approver opens the evidence panel (observed, analysed, proposed, justified, assumptions, projected range, guardrail flags). The approve button enables only after the panel is opened.
4. Approver approves or rejects with a note (`POST /approvals/{id}/decision`).
5. When all required approvals are `approved`, the recommendation becomes `approved`. Any `rejected` closes the request as `rejected`.
6. The approver cannot be the requester (checked in the service).
7. Approved actions are shown as instructions for the user to apply in the platform. The engine does not apply them.
8. The user records `applied_manually` with the time and platform reference. This closes the loop for the next run's learning window.

## 6. Who sees what

| Role | Can see | Can do |
|---|---|---|
| planner | Own requests, runs, recommendations | Create, run, submit, push back, rate |
| campaign_manager | Optimization runs and actions for their campaigns | Approve small budget moves, submit actions, push back |
| media_director | All runs in project | Approve as per matrix, guardrail exceptions |
| client_lead | Recommendations needing client sign-off | Approve as per matrix |
| ad_ops_lead | Tracking-related actions | Approve tracking changes |
| sme | Runs, traces, LLM call metadata (no prompt text) | Rate, comment, tag reasons |
| governance_officer | Audit, guardrails, feedback | Edit guardrails, export audit |
| viewer | Read-only dashboards | None |

## 7. Timing and reminders (V1 simple rules)

- Pending approvals older than 2 working days show a reminder on the dashboard. Email is V2.
- Open pushbacks older than 1 working day show a warning on the run.

## 8. Audit requirements for this flow

Each state change writes one `audit_events` row with `action` in {`recommendation.submitted`, `approval.requested`, `approval.approved`, `approval.rejected`, `pushback.opened`, `pushback.rerun_requested`, `pushback.resolved`, `recommendation.applied_manually`, `recommendation.superseded`}, `before` and `after` states, `actor_type`, and `request_id`.

## 9. Test cases (for the 15-scenario set)

| Test | Expected |
|---|---|
| Planner tries to approve own submission | 403 / `FORBIDDEN` (or `STATE_CONFLICT`) and audit entry |
| Approve without opening evidence | Blocked in UI; API rejects `evidence_viewed` other than `true` with `422` |
| Pushback on observed layer with `DATA_WRONG` | Re-run from ingest; new run has `parent_run_id` |
| Third pushback on same target | Escalation to media director recorded |
| Approve a budget move above 100,000 with one approver | Stays `pending` until client lead and media director both approve |
| Submit with open pushback | `STATE_CONFLICT` |
