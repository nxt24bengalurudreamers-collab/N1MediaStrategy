# Flow — Optimization run (V1 demo)

Status: **Proposal under Gate A waiver D-028.** Diagram: `doc/flowDetails/optimization_run_flow.drawio`. Build spec: `doc/architecture/12_v1_demo_build_spec.md` sections 4, 6, 7.2, 7.3, 7.4 and 11. Contract: `doc/data/plan_json_contract_v1.md`. Containers: `frontend_svc`, `platform_svc`, `optimization_svc`.

## Trigger

A planner in the Optimization tab chooses a use case, picks one DV360 Standard Daily Line Item file (CSV) from their computer, and clicks **Upload and run**. Window and horizon default to 15 and 15 days (configuration).

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Upload daily file | `POST /api/platform/v1/uploads` (multipart `file`, `use_case_id`) | platform: upload, PII scan, answer-key guard | `uploads`, `audit_events` (`upload_stored` or `pii_blocked`) | Local form; object store `<env>/optimization/input/<upload_id>/` |
| 2 | Start run | `POST /api/optimization/v1/runs` (202, `window_days`, `horizon_days`) | optimization: run engine, background thread | `runs` (status `queued`, stages, params), `audit_events` (`run_started`) | `uploads`, `demo_use_cases.json` |
| 3 | Watch stages | `GET /api/optimization/v1/runs/{run_id}` (polled) | platform: run engine | — | `runs.stages_json` |
| 4 | Extracting data | (internal, stage `extracting_data`) | `optimization_svc.daily`: read header by name; keep rows whose Date is a real date (footer skipped); reject duplicate (line item, date). Load the reference brief (`reference_brief` in config) with `platform_svc.brief` | `runs.params_json` (reference) | Object store input; reference IO workbook (server-side, not uploaded) |
| 5 | Building pivot tables (background) | (internal, stage `building_pivots`) | `optimization_svc.daily`: by line item, by day, by channel type | `<env>/optimization/output/<run_id>/pivot_line_item.csv`, `pivot_day.csv`, `pivot_channel.csv`; `runs.params_json` (pivot list) | Parsed rows |
| 6 | Analysing | (internal, stage `analysing`) | `optimization_svc.analysis`: pacing % (cumulative revenue vs budget × elapsed ÷ flight days), KPI index over the last 3 days, quadrant (glossary), tracking-break check (G-11), horizon envelope (step ±20%, remaining budget), viewability guardrail | `runs.params_json` (analysis: observed, analysed, diagnosis, envelopes) | Parsed rows; reference brief |
| 7 | Calling LLM | (internal, stage `calling_llm`) | `platform_svc.llm`: provider and fallback from configuration (adapter choice, retries and failover: `llm_adapter_failover_flow.md`). Payload is aggregated pivots and diagnosis only | `llm_calls`, `<env>/optimization/output/<run_id>/llm/` | Prompt `optimization_svc/prompts/optimization_plan.md` |
| 8 | Parsing LLM output | (internal, stage `parsing_llm_output`) | JSON extract, assemble document in code (from_amount and change_pct set by code), schema check, one repair retry | `llm_calls` | `plan_schema_v1.json` |
| 9 | Validating | (internal, stage `validating`) | Step size (G-10), tracking first (G-11), horizon ≤ remaining budget, identifiers in diagnosis | `plan_versions` (version 1, `valid`), `reasoning_traces` (four layers) | — |
| 10 | Saved | (internal, stage `saved`) | Writes plan JSON | `<env>/optimization/output/<run_id>/plan_v1.json`; `runs.status` = `succeeded` | — |
| 11 | View pivots | `GET /api/optimization/v1/runs/{run_id}/pivots` | optimization | — | `runs.params_json` |
| 12 | View plan | `GET /api/optimization/v1/runs/{run_id}/plan`, `GET .../versions` | platform: run engine | — | `plan_versions`, object store |
| 13 | Ask or change in chat | `POST /api/optimization/v1/runs/{run_id}/chat` | optimization: chat. Reasoning-only reply, or a regenerated action set that goes through steps 8 and 9 | `chat_messages`, `plan_versions` (new version if regenerated), `llm_calls`, `audit_events` (`chat_turn`) | Current plan, diagnosis, envelopes |
| 14 | Preview approval | `POST /api/optimization/v1/runs/{run_id}/approval/preview` | platform | — | latest valid plan |
| 15 | Approve | `POST /api/optimization/v1/runs/{run_id}/approval` (`{plan_version, decision: "approve"}`, 201) | platform: approval; optimization: Excel writer | `approvals`, `runs.approval_status` = `approved`, `<env>/optimization/output/<run_id>/final_plan_<run_id>.xlsx`, `audit_events` (`plan_approved`, `export_created`) | latest valid plan |
| 16 | Download | `GET /api/optimization/v1/runs/{run_id}/export` | platform (`export_downloaded` audit) | `audit_events` | Excel file |
| 17 | Apply in ad platform | (outside the engine) | People apply changes in the ad platform. The engine never writes to a platform (`FEATURE_WRITEBACK=false`) | — | — |
| 18 | Rate the run (optional) | `POST /api/platform/v1/feedback` | platform | `feedback_ratings`, `audit_events` | — |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Upload contains direct identifiers? | Continue | `422 PII_BLOCKED` (not stored) |
| Daily file has the required columns? | Continue | `run failed` with `DATA_INVALID` (missing columns named) |
| Duplicate (line item, date)? | — | `run failed` with `DATA_INVALID` |
| Reference brief available for the use case? | Continue | `run failed` with `NOT_FOUND` |
| Line item in the reference brief? | Pacing and KPI evaluated | Line not classified (warning); no budget action on it |
| Tracking break (conversion KPI, clicks ≥ `TRACKING_BREAK_MIN_CLICKS`, zero conversions)? | Quadrant `not_classified`; action `fix_tracking` only | Quadrant from pacing and KPI |
| Output passes the schema? | Continue | One repair retry; then `needs_review` with `LLM_INVALID_OUTPUT` |
| Budget move ≤ 20% (G-10)? | Continue | Version saved as invalid, `needs_review` with `STEP_SIZE_EXCEEDED` |
| Budget move on a tracking-break line? | — | Version saved as invalid, `needs_review` with `TRACKING_FIRST` |
| Horizon total ≤ remaining budget? | Continue | Version saved as invalid, `needs_review` with `BUDGET_EXCEEDED` |
| Approve: latest version valid, run `succeeded`, not yet approved? | Approve | `409` (`STATE_CONFLICT`, `STALE_PLAN_VERSION`) |

## Error exits

| Error | Caller-visible shape | Retry |
|---|---|---|
| `PII_BLOCKED`, `FILE_TYPE_NOT_ALLOWED`, `ANSWER_KEY_FILE_REJECTED` | `422` envelope | Correct the file and upload again |
| `DATA_INVALID` | Run `failed` at `extracting_data` or `building_pivots` | Re-export the DV360 file |
| `LLM_*` | As in the strategy flow | As in the strategy flow |
| `STEP_SIZE_EXCEEDED`, `TRACKING_FIRST`, `BUDGET_EXCEEDED`, `GROUNDING_FAILED` | Run `needs_review` | Ask for a change in chat, or run again with other window settings |
| `APPROVAL_REQUIRED` | `409` on export | Approve first |

## Analysis rules (code, see spec section 7.2)

- Pacing % = cumulative `Revenue (Adv Currency)` ÷ (line budget × elapsed days ÷ flight days) × 100. Band 90 to 110% is on pace. Elapsed days come from the reference brief, or from the file's last date.
- KPI index over the last three days: target ÷ actual for lower-is-better, actual ÷ target for higher-is-better. Good when ≥ 0.95. Actuals come from the daily file: CPA = cost ÷ conversions, CPCV = cost ÷ complete views, CPV = cost ÷ starts, vCPM = cost ÷ viewable impressions × 1000, video completion rate = complete views ÷ starts.
- Quadrant: on pace and good → Q1; on pace and low → Q2; off pace and good → Q3; off pace and low → Q4. Assumption A-OPT-02: cost means `Total Media Cost (Advertiser Currency)`.

## Background and state

- The run runs in a background thread. Pivot tables are written before analysis, so a planner can open them while the LLM stage runs (`GET .../pivots`).
- Chat is synchronous and refused (`409`) while the run is `queued` or `running`.

## Not verified in V1

- Accuracy of the quadrant result against the answer key. The answer key is a test oracle only and is not read by the product (Phase 2 harness, not built here).
- Multi-file input (V2).
- Whether the reference-brief targets (A-OPT-01) are the right source for the client (Q-053).

## Carried from the earlier full design (deferred, not in V1)

The earlier four-container design of this flow had these gates and steps. They are not in the V1 build. They stay here so the V2 PRD can take them up. Source: the earlier version of this file, in git history at `a52fbc0`.

| Item | Earlier design | Status |
|---|---|---|
| Volume floor (G-09) | Propose actions only when the window has enough data; otherwise "insufficient data", widen the window or wait | V2 (V1 analyses whatever days the file holds and warns) |
| Learning-phase and final-days freeze (G-12, G-13) | Propose pacing-only or no change for a line in learning or in its last days | V2 (no learning-phase input in V1) |
| Required files for the objective (for example floodlight for conversion) | Continue, or warning with reduced depth | V2 (V1 reads one file) |
| Duplicate or missing day in the window | Warning in the validation summary, or block and ask for a re-pull | Duplicates block in V1; missing days warn |
| Pushback and re-run with `parent_run_id` | `POST /api/platform/v1/pushbacks`, `POST /api/optimization/v1/runs/{run_id}/rerun` | V2 |
| Submit an action for approval, approval matrix by amount and type | `POST /api/optimization/v1/actions/{action_id}/submit` | V2 (V1 approves the whole plan) |
| Applied-manually record per action | `optimization_actions` (applied_manually) | V2 (V1 records the approved Excel only) |
| Structured `optimization_actions` and `pacing_snapshots` tables | Written per action and per snapshot | V2 (V1 stores the plan document and the pivots) |
| `APPROVAL_REQUIRED` at a UI apply step | API blocks apply without approval | Partly in V1 (export requires approval) |
