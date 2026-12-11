# Flow — Optimization run (campaign folder, V1 demo)

> **Superseded 2026-12-11 by optimization v1 (decision D-076).** Current design: `doc/data/optimization_v1_pipeline.md`; flows: `doc/flowDetails/optimization_v1_flow.md`, `doc/flowDetails/optimization_v1_review_memory_flow.md`. Kept for history; the daily-file, quadrant and KPI-table code it describes was removed.

Status: **Accepted for build** (owner instruction I-53, decisions D-052 to D-054). Implemented in `optimization_svc`. Diagram: `doc/flowDetails/optimization_run_flow.drawio` (still the earlier single-file design; regenerate from this page). Design: `doc/data/optimization_campaign_folder_v1.md`. Build spec: `doc/architecture/12_v1_demo_build_spec.md` sections 7.2, 7.3 and 11. Contract: `doc/data/plan_json_contract_v1.md`. Containers: `frontend_svc`, `platform_svc`, `optimization_svc`.

## Trigger

A planner in the Optimization tab chooses a campaign (use case) and clicks **Select folder and run**. The campaign folder is on the server (data root `CAMPAIGN_FOLDERS_ROOT`). Nothing is uploaded from the browser. Window and horizon default to 15 and 15 days (configuration).

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Choose campaign | `GET /api/optimization/v1/campaign-folders` | optimization: folder list, filtered by environment | — | campaign root, brief facts |
| 2 | Select folder and run | `POST /api/optimization/v1/campaign-folders/{folder_id}/select` | optimization: PII scan of every CSV, SHA-256 of every file and of the manifest, brief facts | `uploads` (folder path, manifest hash, `pii_status` `clean` or `files_excluded`, findings), `optimization_inputs` (folder, brief, objective, excluded files), `audit_events` | campaign folder |
| 3 | Start run | `POST /api/optimization/v1/runs` (202, `upload_id`, `use_case_id`) | platform: run engine, background thread | `runs` (status `queued`, stages), `audit_events` (`run_started`), `trace_links` (`uses_input`) | `uploads`, `demo_use_cases.json` |
| 4 | Watch stages | `GET /api/optimization/v1/runs/{run_id}` (polled) | platform: run engine | — | `runs.stages_json` |
| 5 | Extracting data | (internal, stage `extracting_data`) | Brief parsed with `platform_svc.brief`. Every CSV (except excluded files) read into a DataFrame; DV360 footer and totals dropped | `optimization_input_files` (one row per CSV, `dataframe_id`, SHA-256, rows, columns, footer rows), `input_frames/<dataframe_id>.csv` in the run output, `trace_links` (`selected_input`, `contains_file`) | campaign folder |
| 6 | Building pivot tables | (internal, stage `building_pivots`) | Daily line-item file: by line item, by day, by channel type | `pivot_*.csv`, `runs.params_json` (pivot list) | daily-line-item DataFrame |
| 7 | Analysing | (internal, stage `analysing`) | Pacing, KPI index, quadrant, tracking break, horizon envelope on the daily file (rules below) | `runs.params_json` (analysis), `optimization_run_summary` | daily-line-item DataFrame, brief |
| 8 | Building KPI table | (internal, stage `building_kpis`) | KPI engine: every metric the files support, by campaign total and by each breakdown the file has; missing breakdown shown as `all`; balanced view for the model | `optimization_kpi_tables`, `optimization_kpi_rows`, `optimization_metric_availability`, `kpi_view.json`, `trace_links` (`derived_from`) | DataFrames, `kpi_catalogue.json` |
| 9 | Calling LLM | (internal, stage `calling_llm`) | `platform_svc.llm` (adapter and fallback from configuration). Payload: campaign facts, budget, envelopes, diagnosis, KPI view, current insertion orders, constraints | `llm_calls`, `llm/` prompt and response files, `trace_links` (`input_to_llm`) | `optimization_plan.md` (prompt `optimization.v2`) |
| 10 | Parsing LLM output | (internal, stage `parsing_llm_output`) | JSON extract; code assembles the plan (from amounts, change %, totals, KPI calculations); schema check; one repair retry | `llm_calls` (repair call, if any) | `plan_schema_v1.json` |
| 11 | Validating | (internal, stage `validating`) | Budget, step size, tracking first, grounding of line ids, insertion-order totals (rules below) | `plan_versions` (valid or invalid), `reasoning_traces`, `trace_links` (`produced_by`) | — |
| 12 | Saved | (internal, stage `saved`) | Plan JSON | `plan_v<n>.json`; `runs.status` = `succeeded` | — |
| 13 | View pivots, analysis summary | `GET .../runs/{run_id}/pivots`, `GET .../runs/{run_id}/analysis-summary` | optimization | — | `runs.params_json`, `optimization_run_summary` |
| 14 | View plan | `GET /api/optimization/v1/runs/{run_id}/plan`, `GET .../versions` | platform: run engine | — | `plan_versions`, object store |
| 15 | Review and approval chat | `POST /api/optimization/v1/runs/{run_id}/chat` | optimization: chat. Reply, or a regenerated plan with insertion orders | `chat_messages`, `plan_versions` (new version if regenerated), `llm_calls`, `audit_events` (`chat_turn`), `trace_links` (`replied_to`, `replied_with`, `answered_by`, `created_version`) | current plan, KPI view |
| 16 | Preview approval | `POST /api/optimization/v1/runs/{run_id}/approval/preview` | platform | — | latest valid plan |
| 17 | Approve | `POST /api/optimization/v1/runs/{run_id}/approval` (`{plan_version, decision: "approve"}`, 201) | platform: approval; optimization: Excel writer | `approvals`, `runs.approval_status` = `approved`, `final_plan_<run_id>.xlsx`, `audit_events`, `trace_links` (`approved_as`, `exported_as`) | latest valid plan |
| 18 | Download | `GET /api/optimization/v1/runs/{run_id}/export` | platform (`export_downloaded` audit) | `audit_events` | Excel file: insertion orders and line items first |
| 19 | Apply in ad platform | (outside the engine) | People apply changes in the ad platform. The engine never writes to a platform (`FEATURE_WRITEBACK=false`) | — | — |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Campaign enabled for this environment? | Continue | `404 NOT_FOUND` on select |
| Folder holds a media brief (exactly one)? | Continue | `422 BRIEF_INVALID` on select, or `run failed` |
| A CSV holds direct identifiers (PII scan)? | File is excluded: never read, recorded in `optimization_inputs.excluded_files_json` and `uploads.pii_findings`. Folder continues (`pii_status` `files_excluded`) | — (the folder is not blocked; decision D-055) |
| Daily line-item file present (role `daily_line_item`)? | Continue | `run failed` with `DATA_INVALID` |
| Daily file has the required columns and no duplicate (line item, date)? | Continue | `run failed` with `DATA_INVALID` |
| Metric's columns present in a file? | Metric computed for that file | Reported in `optimization_metric_availability` as `missing_columns` (no value) |
| Denominator non-zero? | Value computed | `zero_denominator` (no value) |
| Line item in the brief? | Pacing and KPI evaluated | Line not classified (warning); no budget action |
| Tracking break (conversion KPI, clicks ≥ `TRACKING_BREAK_MIN_CLICKS`, zero conversions)? | Quadrant `not_classified`; action `fix_tracking` only | Quadrant from pacing and KPI |
| Output passes the schema? | Continue | One repair retry; then `needs_review` with `LLM_INVALID_OUTPUT` |
| Budget move ≤ 20% (G-10)? | Continue | `needs_review` with `STEP_SIZE_EXCEEDED` |
| Budget move on a tracking-break line? | — | `needs_review` with `TRACKING_FIRST` |
| Horizon total ≤ remaining budget? | Continue | `needs_review` with `BUDGET_EXCEEDED` |
| Insertion orders present and every line id in the brief or a `PROP-` id? | Continue | `needs_review` with `GROUNDING_FAILED` |
| Insertion-order budgets add to their lines and to the horizon total? | Continue | `needs_review` with `GROUNDING_FAILED` |
| Approve: latest version valid, run `succeeded`, not yet approved? | Approve | `409` (`STATE_CONFLICT`, `STALE_PLAN_VERSION`) |

## Error exits

| Error | Caller-visible shape | Retry |
|---|---|---|
| `NOT_FOUND` (campaign, folder), `BRIEF_INVALID` | `404` or `422` envelope on select | Check the campaign and the folder |
| `DATA_INVALID` | Run `failed` at `extracting_data` or `building_pivots` | Fix the file in the folder and run again |
| `LLM_*` | As in the strategy flow | As in the strategy flow |
| `STEP_SIZE_EXCEEDED`, `TRACKING_FIRST`, `BUDGET_EXCEEDED`, `GROUNDING_FAILED` | Run `needs_review` | Ask for a change in chat, or run again |
| `APPROVAL_REQUIRED` | `409` on export | Approve first |

## Analysis rules (code, `analytics/analysis.py`)

- Pacing % = cumulative `Revenue (Adv Currency)` ÷ (line budget × elapsed days ÷ flight days) × 100. Band 90 to 110% is on pace. Elapsed days come from the brief, or from the file's last date.
- KPI index over the last three days: target ÷ actual for lower-is-better, actual ÷ target for higher-is-better. Good when ≥ 0.95.
- Quadrant: on pace and good → Q1; on pace and low → Q2; off pace and good → Q3; off pace and low → Q4.
- Cost for the KPI table: `Revenue (Adv Currency)`, the first candidate in `kpi_catalogue.json` (as in the dataset's ground-truth rules).

## KPI rules (code, `analytics/kpi_engine.py`, config `kpi_catalogue.json`)

- Every metric in the catalogue is computed for every file whose columns exist (brute force). Ratios from summed numerators and denominators. Cumulative reach uses the latest value per line item.
- The objective (from the brief) marks the metrics suggested for the model. Other computed metrics may also be used by the model, with a reason.
- The model receives a balanced view: campaign totals and the top 5 groups per breakdown and file. Every row has a `kpi_row_id` the model cites.

## Background and state

- The run runs in a background thread. Pivots and KPI rows are written before the model call, so a planner can open the pivots while the LLM stage runs.
- Chat is synchronous and refused (`409`) while the run is `queued` or `running`.
- Every object used is linked in `trace_links` (relations in `doc/data/optimization_campaign_folder_v1.md` section 6). Start at the approval or a plan version to reach the model call, the KPI table and the data frames.

## Not verified in V1

- Accuracy of the KPI values against an independent calculation. The answer key is a test oracle only and is not read by the product.
- Six campaigns (DS05, DS13, DS22, DS24, DS27, DS28) stop at `needs_review` with `BUDGET_EXCEEDED`: their remaining budget is below the lower bound of the step rule (the horizon cannot fit with every line cut by 20%). This is correct behaviour; the owner decides.
- Whether the reference-brief targets are the right source for the client (Q-053).
- The `CTC` and `CTI` definitions are assumptions in config (Q-062).

## Carried from the earlier full design (deferred, not in V1)

| Item | Earlier design | Status |
|---|---|---|
| Volume floor (G-09) | Propose actions only when the window has enough data | V2 (V1 analyses whatever days the file holds and warns) |
| Learning-phase and final-days freeze (G-12, G-13) | Pacing-only or no change in learning or in the last days | V2 |
| Pushback and re-run with `parent_run_id` | `POST /api/platform/v1/pushbacks`, `POST /api/optimization/v1/runs/{run_id}/rerun` | V2 |
| Submit an action for approval, approval matrix by amount and type | `POST /api/optimization/v1/actions/{action_id}/submit` | V2 (V1 approves the whole plan) |
| Applied-manually record per action | `optimization_actions` (applied_manually) | V2 (V1 records the approved Excel only) |
| Browser upload of a campaign folder | Multi-file upload | V2 (V1 reads the server folder) |
| Graphs and dashboards per campaign | Charts from the KPI tables | V2, parked: `doc/architecture/17_v2_parked_optimization_insights_and_three_options.md` (also the chat dock and three options) |
