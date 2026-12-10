# Flow — Optimization run (UC-2)

Status: **Proposal for Gate A.** Diagram: `doc/flowDetails/optimization_run_flow.drawio`. Containers: `frontend_svc`, `platform_svc`, `optimization_svc`.

## Trigger

Campaign manager or planner selects a campaign and a window (for example last 7 days), then clicks "Analyse".

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Upload DV360 flight files | `POST /api/platform/v1/dataset-versions` | platform: dataset upload service | `platform.dataset_versions`, `platform.dataset_files`, `platform.pii_scan_results` | Object store |
| 2 | Validation result | `GET /api/platform/v1/dataset-versions/{id}/validation` | platform | — | `platform.dataset_versions` |
| 3 | Start analysis | `POST /api/optimization/v1/campaigns/{campaign_id}/analyses` (202) | optimization: run orchestrator | `optimization.optimization_runs` (queued) | — |
| 4 | Load campaign, IO and line items | (internal) | Ingest service (file parsing in code) | `optimization.campaigns`, `optimization.insertion_orders`, `optimization.line_items` | `platform.dataset_files` |
| 5 | Load daily facts and verification | (internal) | Ingest service; key and duplicate checks | `optimization.daily_performance` | Object store |
| 6 | Check data quality | (internal) | Validation checks (`08_...` section 5); tracking-break check | `platform.reasoning_traces` (observed) | `optimization.daily_performance` |
| 7 | Compute pacing and KPI index | (internal) | Pacing and KPI analyst (code) | `optimization.pacing_snapshots`, `platform.reasoning_traces` (analysed) | Line items, daily facts, guardrail policies |
| 8 | Classify quadrant | (internal) | Quadrant classifier (code) | `optimization.pacing_snapshots.quadrant`, `platform.reasoning_traces` (analysed) | Snapshots |
| 9 | Diagnose drivers | (internal) | Driver diagnoser (code for numbers; LLM narrative) | `platform.reasoning_traces` (analysed, justified), `platform.llm_calls` | Change history, CPM, CTR, CVR |
| 10 | Draft optimization strategy JSON | (internal) | Optimization strategy composer (LLM): ordered actions; observed evidence and projected effect kept separate. Guardrail check (G-09 to G-13) | `optimization.optimization_actions` (draft), `platform.reasoning_traces` (proposed, justified), `platform.llm_calls` | Guardrails, approval matrix |
| 11 | Validate output | (internal) | Grounding (G-15), step size (G-10), tracking-first (G-11), freeze rules (G-12, G-13) | `optimization.optimization_runs` → `succeeded` or `needs_review` | — |
| 12 | Review layers | `GET /api/platform/v1/runs/{trace_id}/traces` | platform | — | `platform.reasoning_traces` |
| 13 | Pushback (optional) | `POST /api/platform/v1/pushbacks` then `POST /api/optimization/v1/runs/{run_id}/rerun` | platform; optimization | `platform.pushbacks`; new `optimization_runs` row with `parent_run_id` | Original run |
| 14 | Submit action | `POST /api/optimization/v1/actions/{action_id}/submit` | optimization → platform approvals | `platform.approvals` (pending), `optimization.optimization_actions` (pending_approval) | Approval matrix (amount, type) |
| 15 | Approver decides | `POST /api/platform/v1/approvals/{id}/decision` | platform | `platform.approvals`, `optimization.optimization_actions` (approved or rejected), `platform.audit_events` | — |
| 16 | Export optimization plan as Excel (after approval) | `GET /api/optimization/v1/runs/{run_id}/export?format=xlsx` | optimization: plan writer (`FEATURE_EXPORT_XLSX`) | `platform.audit_events` (export event) | `optimization.optimization_actions` (approved only) |
| 17 | User applies change in ad platform and records it | (UI action; V1 manual record) | optimization | `optimization.optimization_actions` (applied_manually), `platform.audit_events` | — |
| 18 | Rate the run | `POST /api/platform/v1/feedback` | platform | `platform.feedback_ratings` | — |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Required files present (for example floodlight for conversion objective)? | Continue | `DATASET_REJECTED` or warning with reduced depth (listed) |
| Duplicate key or missing day in window? | Continue after warning in validation summary | Block the window and ask for re-pull |
| Tracking break detected? | Diagnosis is "fix tracking"; no budget action (G-11) | Continue |
| Volume floor met (G-09)? | Propose actions | "Insufficient data"; widen window or wait |
| Line in learning or final-days freeze (G-12, G-13)? | Propose pacing-only or no change | Propose structural actions |
| Step size ≤ 20% (G-10)? | Propose | Split into steps |
| Output grounded (G-15)? | Succeeded | Retry once; then `needs_review` |

## Error exits

| Error | Caller-visible shape | Retry |
|---|---|---|
| `VALIDATION_FAILED` | At step 2 or 4, check list | Re-upload |
| `PII_BLOCKED` | At step 1, columns listed | Mask or remove, re-upload |
| `ANSWER_KEY_FILE_REJECTED` | At step 1 | Remove the file |
| `LLM_*` | Run `failed` or `needs_review` | As strategy flow |
| `APPROVAL_REQUIRED` | At step 14 if user tries to apply without approval (API blocks; UI disabled) | Submit for approval |

## Not verified in V1

- Accuracy of the quadrant result against the full answer key (Phase 2 harness).
- Whether learning-phase rules flag the right lines on the pack (depends on change history quality).
- Usefulness of projected ranges to planners (Phase 3).
