# AI impact assessment (draft)

Status: Draft (added 2026-12-11)
Checklist items covered: AIG-02, AIG-15, AIG-16 (supports AIG-19)
Owner role: AI governance lead, with the product owner and a media SME

Scope: V1 strategy and optimization flows on synthetic DV360 data. The assessment must be repeated before real client data is used.

## 1. Scale

| Score | Likelihood | Impact |
|---|---|---|
| 1 | Rare | Minor: easy to spot and fix before approval |
| 2 | Possible | Moderate: a weaker plan reaches the client, small money effect |
| 3 | Likely | Major: wrong money moved, client trust or contract harmed |

Risk = likelihood x impact (1 to 9). 1-2 low, 3-4 medium, 6-9 high.

## 2. Risk register

| # | Risk | L | I | Inherent | Mitigation in place (evidence) | Residual |
|---|---|---|---|---|---|---|
| R1 | **Wrong numbers**: model miscounts or invents figures | 3 | 3 | 9 | Code computes every amount; model gives percentages or line amounts only (D-059). Strategy: `strategy_svc/src/strategy_svc/services/plan.py:163-200`; optimization reconcile `optimization_svc/src/optimization_svc/services/proposal.py:145-185`; blocking checks `plan.py:361-386`, `proposal.py:362-384`. Total budget cell cannot change (`BUDGET_CHANGED`, D-065) | 3 (medium): narrative text can still quote a wrong number; no automated text-vs-number check |
| R2 | **Over-reliance**: planner approves without reading | 3 | 2 | 6 | Pop-up with highlights, budget and open warnings, safer button focused first (`frontend_svc/src/components/ApproveModal.jsx:14-46,74-76`). Only the latest valid version can be approved (`platform_svc/src/platform_svc/services/plan_runs.py:463-470`) | 4 (medium): pop-up does not show confidence or risks; no "evidence viewed" gate (design in `doc/governance/13_hitl_pushback_approval.md` section 5) |
| R3 | **Bias / unfair exclusion**: geography or audience cut without reason | 2 | 2 | 4 | Optimization compares dimension values by KPI index only; prompt says dimensions are never crossed (`optimization_svc/prompts/optimization_plan.md`). Age and gender files are not v1 inputs (`OPTIMIZATION_DIMENSION_FILES` default) | 4 (medium): no bias review record (AIG-19); no rule against protected characteristics in prompts |
| R4 | **Misuse**: tool used to target minors or sensitive groups, or special ad categories | 2 | 3 | 6 | Prompts forbid personal data; human approval | 6 (high): no sensitive-category rule in prompts or code (see `doc/compliance/media_brand_safety_and_benchmark_register.md`) |
| R5 | **Prompt injection** through brief cells or chat | 2 | 2 | 4 | Brief cells sent as data inside JSON; output checked by code; human approval | 4 (medium): no injection test, no instruction-hierarchy text in prompts (`doc/compliance/test_red_team_and_safety_test_plan.md`) |
| R6 | **Client data leak across tenants** | 2 | 3 | 6 | Every run read filtered by `environment_id` (`plan_runs.py:279-284`); memory fetch limited to seed rows plus own environment (`optimization_svc/src/optimization_svc/services/memory.py:73-74`). Tests: `tests/test_v1_e2e.py::test_cross_environment_runs_are_hidden`, `optimization_svc/tests/test_proposal_and_memory.py::test_memory_fetch_never_reads_another_environment` | 3 (medium): logical isolation only (D-030) |
| R7 | **Personal data reaches the model** | 2 | 3 | 6 | Upload scan blocks emails, phones, card numbers and identifier headers (`platform_svc/src/platform_svc/services/pii.py`); optimization sends aggregates only. Read-only scan of 26 stored prompt files: 0 hits (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md` check 16) | 3 (medium): chat text and planner notes copied into memory are not scanned (`optimization_svc/src/optimization_svc/api/routes.py:40-50`) |
| R8 | **Guardrail breach approved** (viewability, IVT, brand safety) | 2 | 3 | 6 | Viewability evaluated and shown; failing line must be cut or fixed (`proposal.py:105-109`); IVT and brand safety shown as `not_evaluated` (`optimization_svc/src/optimization_svc/analytics/pacing.py:156-169`) | 4 (medium): strategy flow does not evaluate guardrails in code |
| R9 | **Provider outage or bad output** | 3 | 1 | 3 | Retries and labelled fallback (`platform_svc/src/platform_svc/llm/core.py:72-101`); one repair retry, then `needs_review` (`strategy_svc/src/strategy_svc/services/pipeline.py:38-56`) | 2 (low) |
| R10 | **Harm to client**: plan breaks flight dates or platform minimums | 2 | 2 | 4 | Human approval; spend to date fixed in optimization | 4 (medium): no code check for minimum spends or flight dates (MED-06) |
| R11 | **Unlabelled projections read as facts** | 2 | 2 | 4 | Projections only in `projections`, labelled "projected, assumption-based" in UI (`frontend_svc/src/components/PlanSections.jsx:140-148`) and Excel (`strategy_svc/src/strategy_svc/export/excel.py:181`, `optimization_svc/src/optimization_svc/export/excel.py:136`) | 2 (low) |

## 3. Pushback and override (AIG-15)

| Requirement | Status | Evidence |
|---|---|---|
| Planner can reject or redirect | Partial | Chat can redirect and create a new version (`plan_runs.py:391-437`). There is no "reject" decision: `approvals.decision` allows only `approved` (`platform_svc/migrations/0001_v1.sql:139`) |
| Reason codes stored | Missing for pushback | No `pushbacks` table in V1. `feedback_ratings.reason_code` exists but is free text up to 60 characters (`platform_svc/src/platform_svc/models/requests.py:35`) and the UI does not send it (`frontend_svc/src/components/FeedbackBar.jsx`) |
| AI cannot approve its own output | Implemented by design | Approval needs an authenticated user call (`plan_runs.py:458-489`); no code path calls it from a pipeline |
| Requester cannot approve own change | Missing | Any user of the environment can approve (design in `13_hitl_pushback_approval.md` section 5.6) |

## 4. Over-reliance (AIG-16)

| Requirement | Status | Evidence |
|---|---|---|
| Outputs called recommendations | Not verified | UI wording not reviewed screen by screen |
| Key risks and confidence in approval pop-up | Partial | Pop-up shows highlights, budget and warning count only (`ApproveModal.jsx:14-46`). Optimization page shows confidence, assumptions, risks (`frontend_svc/src/components/OptimizationOutput.jsx:195-197`) |
| Low confidence flagged before approval | Missing | Confidence is a model-reported label; no code flag |

## 5. Residual risk summary

High: R4 (sensitive categories). Medium: R1, R2, R3, R5, R6, R7, R8, R10. Low: R9, R11. Acceptable for a synthetic-data demo; not acceptable for real client data until R4, R2 and R5 are treated.

## 6. Proposed treatments (not implemented)

1. Add sensitive-category and protected-characteristic rules to all prompts, plus a code check on line-item text (R3, R4).
2. Show confidence, top risks and guardrail status in the approval pop-up; flag `low` confidence (R2).
3. Add a pushback record with the reason codes of `13_hitl_pushback_approval.md` section 3 and a `rejected` decision (AIG-15).
4. Scan chat text and planner notes with the PII rules before storage and before memory write (R7).
5. Run the red-team plan and the evaluation protocol before any real data (R1, R5).

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| AI governance lead | | | |
| Product owner | | | |
| Media SME | | | |
| Legal / privacy | | | |

## Gaps and open actions

1. No independent review has been done; scores are the author's proposal.
2. No bias review record exists (AIG-19).
3. Treatments in section 6 are not built.
4. Real-client assessment (data processing, provider terms, Q-061) is still open.
