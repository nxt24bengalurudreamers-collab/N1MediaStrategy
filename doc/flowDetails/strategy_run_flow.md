# Flow — Strategy run (UC-1)

Status: **Proposal for Gate A.** Diagram: `doc/flowDetails/strategy_run_flow.drawio`. Containers: `frontend_svc`, `platform_svc`, `strategy_svc`.

## Trigger

Planner submits a strategy request in the UI and clicks "Run strategy".

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Upload IO workbook and planning references | `POST /api/platform/v1/dataset-versions` | platform: dataset upload service | `platform.dataset_versions`, `platform.dataset_files`, `platform.pii_scan_results`, `platform.audit_events` | Object store |
| 2 | See validation result | `GET /api/platform/v1/dataset-versions/{id}` | platform | — | `platform.dataset_versions` |
| 3 | Create request | `POST /api/strategy/v1/requests` | strategy: request service | `strategy.strategy_requests`, `platform.audit_events` | `platform.projects`, `platform.dataset_versions` |
| 4 | Click Run | `POST /api/strategy/v1/requests/{id}/runs` (202) | strategy: run orchestrator | `strategy.strategy_runs` (queued) | — |
| 5 | Extract brief fields | (internal) | Brief extractor (IO parse in code; text via LLM) | `platform.reasoning_traces` (observed), `platform.llm_calls` | `platform.dataset_files` (object store) |
| 6 | Check constraints and budget | (internal) | Constraint checker, G-01 and G-02 | `platform.guardrail_violations` (if any) | `strategy.strategy_requests` |
| 7 | Check availability | (internal) | Availability checker (rules) | `platform.reasoning_traces` (analysed) | Market and channel config |
| 8 | Cost channels | (internal) | Costing engine (formulas) | `strategy.channel_allocations` (projected fields), `platform.reasoning_traces` (analysed) | Rate assumptions (config) |
| 9 | Propose mix and flighting | (internal) | Mix proposer (LLM) | `strategy.flighting_plan`, `strategy.strategy_recommendations` (draft), `platform.reasoning_traces` (proposed, justified), `platform.llm_calls` | — |
| 10 | Validate output | (internal) | Grounding check (G-15), budget sum (G-01), layer completeness (G-08) | `strategy.strategy_runs` → `succeeded` or `needs_review` | — |
| 11 | View four layers | `GET /api/platform/v1/runs/{trace_id}/traces` | platform | — | `platform.reasoning_traces` |
| 12 | Pushback on a layer (optional) | `POST /api/platform/v1/pushbacks` then `POST /api/strategy/v1/runs/{run_id}/rerun` | platform: pushback service; strategy: re-run | `platform.pushbacks`, `strategy.strategy_runs` (new, with `parent_run_id`) | Original run |
| 13 | Submit for approval | `POST /api/strategy/v1/recommendations/{id}/submit` | strategy → platform approvals | `platform.approvals` (pending), `strategy.strategy_recommendations` (pending_approval) | Approval matrix |
| 14 | Approver decides | `POST /api/platform/v1/approvals/{id}/decision` | platform: approval service | `platform.approvals`, `strategy.strategy_recommendations` (approved or rejected), `platform.audit_events` | — |
| 15 | Export final plan as Excel (after approval) | `GET /api/strategy/v1/runs/{run_id}/export?format=xlsx` | strategy: plan writer (`FEATURE_EXPORT_XLSX`) | `platform.audit_events` (export event) | `strategy.strategy_recommendations` (approved only) |
| 16 | Rate the run | `POST /api/platform/v1/feedback` | platform | `platform.feedback_ratings` | — |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Brief fields complete? | Continue to step 6 | Stop with `VALIDATION_FAILED`; list missing fields |
| Budget and constraints satisfied (G-01, G-02)? | Continue to step 7 | Stop with `BUDGET_EXCEEDED` or `GUARDRAIL_BLOCKED`; show the rule; offer re-run with new budget |
| Channel available in market (G-18)? | Keep channel | Drop channel; explain in layer 2 |
| Minimum spend met for lead and support roles (G-03)? | Keep | Warning; drop with explanation |
| Output valid JSON and grounded (G-15)? | Succeeded | One retry; then `needs_review` with raw output in trace |
| Pushback open? | Block submission (`STATE_CONFLICT`) | Submission allowed |

## Error exits

| Error | Caller-visible shape | Retry |
|---|---|---|
| `LLM_TIMEOUT` / `LLM_PROVIDER_ERROR` | Run `failed`, `error_code` set, error envelope on status | Manual retry button |
| `LLM_INVALID_OUTPUT` | Run `needs_review` | Pushback or re-run |
| `LLM_COST_CAP` | Run `failed` with partial trace | Raise cap in config (admin) |
| Dataset rejected | At step 1, `DATASET_REJECTED` with checks | Re-upload |

## Not verified in V1

- Behaviour with several runs in parallel on one request.
- Actual provider latency for the proposal step (mock in local).
- Quality of the mix proposals against SME expectations (Phase 3 validation).
