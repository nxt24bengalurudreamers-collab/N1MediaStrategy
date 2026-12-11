# 11 — Governance and Guardrails

Status: **Draft for Gate A.** The domain list of guardrails (whiteboard: "List of guardrails (domain)") is a first draft from the playbook. The governance officer and media director must confirm it (CSV Q-017 to Q-021).

## 1. Governance model

| Element | Rule |
|---|---|
| AI role | Proposes and drafts. Never applies, publishes or sends (see HITL, `13_...`) |
| Decision owner | The approver named by the approval matrix (section 3). Never the requester for their own change |
| Policy owner | Governance officer owns guardrail policies and thresholds; changes are audited |
| Model owner | Product owner, with the AI ops view in `14_...` |
| Change to a guardrail | Edit through `PUT /guardrail-policies/{code}`, audit event written, version noted in `decision_log.md` for material changes |
| Exception | A breach can be approved only by the role in the matrix, with a written note. It is never silent |
| Review cadence | Guardrails and matrix reviewed at each phase gate and after each feedback cycle |

## 2. Guardrail catalogue (V1)

Each guardrail is a row in `platform.guardrail_policies`. `severity`: `blocking` stops the output from being proposed; `warning` shows it and requires acknowledgement; `info` is logged only.

| Code | Name | Rule | Default | Severity | Applies to | Source |
|---|---|---|---|---|---|---|
| G-01 | Budget not exceeded | Sum of allocations or actions equals budget within 0.01; no output may exceed the request budget | Exact | blocking | UC-1, UC-2 | Challenge "stay within budget"; playbook |
| G-02 | Channel constraints respected | Min spend, max share, blocked channels from brief and market rules | Brief values, else env | blocking | UC-1 | Challenge "within constraints"; `UNSUPPORTED_CHANNELS` |
| G-03 | Minimum viable spend | A channel with a role must meet the minimum; otherwise it is dropped and the drop is explained | `MIN_SPEND_FOR_CALL` per channel | warning | UC-1 | Playbook step 6 |
| G-04 | Viewability floor | Viewability ≥ 70% on display, video, YouTube | `GUARDRAIL_VIEWABILITY_MIN` | warning (blocking for a recommendation to scale) | UC-2 | IO workbook; playbook |
| G-05 | IVT ceiling | IVT ≤ 2% | `GUARDRAIL_IVT_MAX` | warning | UC-2 | IO workbook |
| G-06 | Brand-unsafe ceiling | Brand-unsafe ≤ 0.5% | `GUARDRAIL_BRAND_UNSAFE_MAX` | warning | UC-2 | IO workbook |
| G-07 | Frequency cap | Recommended frequency does not exceed the cap per line item per week | IO value | blocking for increases | UC-1, UC-2 | IO workbook; playbook |
| G-08 | Four-layer completeness | A run cannot reach `succeeded` without all four layers | Always on | blocking | UC-1, UC-2 | Product requirement I-18 |
| G-09 | Volume floor for a call | No budget-move recommendation below volume floor (conversions or spend in window); widen window or mark "insufficient data" | `MIN_CONVERSIONS_FOR_CALL`, `MIN_SPEND_FOR_CALL` | warning | UC-2 | Playbook signal-or-noise rules |
| G-10 | Step size limit | Single budget or bid change ≤ 20% per step; larger changes split into steps | `MAX_BUDGET_CHANGE_PCT_PER_STEP` | blocking | UC-2 | Playbook |
| G-11 | Tracking before media | If a tracking break is detected, the diagnosis is "fix tracking" and no budget action is proposed for that line | Rule | blocking for budget actions | UC-2 | Playbook |
| G-12 | Learning-phase protection | Do not propose structural change on a line in learning (edited recently); mark "in learning" | Days since last change: env (proposed 3) | warning | UC-2 | Playbook (learning phase) |
| G-13 | End-of-flight protection | No structural changes in the last 3 to 5 days of flight; only pacing | `LAST_DAYS_NO_STRUCTURAL` (proposed 5) | blocking for structural actions | UC-2 | Playbook final quarter |
| G-14 | Restricted categories | Blocked categories from client and law (for example alcohol, pharma, gambling, political, financial products) | Governance list | blocking | UC-1, UC-2 | Domain list (open) |
| G-15 | No invented facts | Every number in the output is grounded or labelled as an assumption | Always on | blocking | All | `05_...` section 6 |
| G-16 | Observed vs projected separation | Projected values never appear in an observed field | Always on | blocking | All | Challenge must-have |
| G-17 | No direct identifiers | Outputs and prompts carry no direct identifiers | Always on | blocking | All | `12_...` |
| G-18 | Market and channel availability | Channel must be available in the market (for example TikTok not in India) | `UNSUPPORTED_CHANNELS` | blocking | UC-1 | Playbook availability |
| G-19 | Currency consistency | All money in one currency per run; conversion is not done silently | Currency of IO | blocking | All | Product rule |
| G-20 | Kill switch | Platform-wide switch that stops new AI runs and keeps the approval queue | `AI_RUNS_ENABLED` (default true) | blocking | All | Governance |
| G-21 | Usage quotas (Proposed, D-095) | Per-user and per-client token and cost quotas, daily and monthly, set by the admin. 80%: warning to user and admin. 100%: new runs and chat turns refused with `QUOTA_EXCEEDED` (429); approvals and exports still allowed. Admin override needs a written reason and is audited | `QUOTA_USER_DAILY_TOKENS`, `QUOTA_USER_DAILY_USD`, `QUOTA_ENV_MONTHLY_USD`, `QUOTA_SOFT_PCT` | warning at soft limit, blocking at hard limit | All | Product owner I-63 |

## 3. Approval matrix (V1 defaults, from the playbook)

| Change | Threshold | Approver role | Notes |
|---|---|---|---|
| Budget move | Up to 25,000 (currency) | campaign_manager | Requester cannot approve own change |
| Budget move | 25,000 to 100,000 | media_director | |
| Budget move | Over 100,000, or adding or removing a channel | client_lead + media_director | Both must approve (two `approvals` rows) |
| Bid change | Above 20% | media_director | |
| Brand-safety or viewability settings | Any | media_director | Never below the brief minimum |
| Tracking or measurement | Any | ad_ops_lead | |
| Guardrail exception | Any breach that is accepted | Role of the guardrail's severity: warning → media_director; blocking → governance_officer | Written note required |

Escalation: a guardrail breach (for example more than 20% of a channel's remaining budget) is escalated one level, not applied silently (playbook).

## 4. Data governance

| Topic | Rule |
|---|---|
| Data owner | The client account owns its data; the project owner records the owner in `projects` (field to add in V1 DDL if confirmed) |
| Data classification | Public, internal, confidential, restricted. Pack data is "internal (synthetic)". Client data is "confidential" unless the client says otherwise |
| Lineage | Every dataset version has checksums, file list and validation summary. Every run references its dataset version |
| Quality | Validation checks per `08_dataset_contract_dv360.md` section 5. Failures block the version |
| Retention | Proposed: dataset files 12 months; traces and LLM logs 24 months; audit events per company policy (CSV Q-022) |
| Deletion | Deleting a project removes its uploads and derived rows; audit events remain (append-only) with the deletion recorded |

## 5. Human factors guardrails

- Every approval screen shows the four layers, the assumptions and the projected range. No one-click approval without viewing the evidence (the approve button is enabled after the evidence panel is opened).
- Pushback is always available. The UI never hides the option to disagree.
- Ratings are not used to rank people. Feedback is about outputs.

## 6. Domain guardrails still to confirm

These are open for the SME and governance officer:

1. Restricted categories list and client-specific exclusions (Q-017).
2. Frequency cap defaults if the IO has none (Q-018).
3. Brand-safety thresholds beyond the IO workbook (Q-019).
4. Whether numeric tolerance for "grounded" is exact or rounded to the displayed precision (Q-020).
5. Minimum volume floors: conversions vs spend, and the currency basis for the spend floor (Q-021).
