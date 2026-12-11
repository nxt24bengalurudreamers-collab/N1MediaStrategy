# Optimization data contract and data flow (V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: DOC-04 (support), DGV-04 (support), PRV-05 (support)
Owner role: Optimization developer (facts), data protection lead (privacy notes)

Field dictionary: `doc/data/data_dictionary_v1.md` sections 4 to 8. Design: `doc/data/optimization_v1_pipeline.md`, `doc/data/optimization_campaign_folder_v1.md`. Flow charts: `doc/flowDetails/optimization_v1_flow.md`, `doc/flowDetails/optimization_v1_review_memory_flow.md`. DV360 dataset contract: `doc/data/08_dataset_contract_dv360.md`.

## 1. Input: the campaign folder

- Root: `CAMPAIGN_FOLDERS_ROOT` (`.env.example`: `localOnly/general/inputs/CH031_DV360_Synthetic_Datasets`). A folder is listed only if it holds a `*Media_Brief*.xlsx` file at its top level. Folders starting with `_` (including `_answer_key`) are never read (`ingest/campaign_folder.py` `list_folders`).
- The planner selects a folder; nothing is uploaded from the browser (`POST /api/optimization/v1/campaign-folders/{folder_id}/select`).

### File roles (defaults in `optimization_svc/src/optimization_svc/config.py`)

| Role | Pattern | Used for | Env var |
|---|---|---|---|
| `media_brief` | `*Media_Brief*.xlsx` (exactly one; `~$` lock files ignored) | Budgets, IOs, line items, KPI targets, guardrails (`platform_svc/src/platform_svc/services/brief.py`) | fixed |
| `sdf_insertion_orders` | `*SDF-InsertionOrders*.csv` | IO settings the model may change | `OPTIMIZATION_SDF_IO_FILE` |
| `sdf_line_items` | `*SDF-LineItems*.csv` | Line item settings (bid, frequency, pacing, targeting, brand safety) | `OPTIMIZATION_SDF_LI_FILE` |
| `creative` | `*Creative*.csv` | Creative pivot **and** line-item delivery for pacing (`OPTIMIZATION_LINE_ITEM_SOURCE=creative`) | `OPTIMIZATION_DIMENSION_FILES` |
| `device` | `*Device*.csv` | Device pivot (Device Type, Environment) | `OPTIMIZATION_DIMENSION_FILES`, `OPTIMIZATION_DIMENSION_COLUMNS` |
| `geography` | `*Geography*.csv` | Geography pivot (Country, Region) | same |
| Other CSVs (daily line item, exchange, age and gender, time of day, video, reach, Floodlight, verification, change history) | — | **Scanned for PII but not read** in V1 (`doc/data/optimization_v1_pipeline.md` sections 2 and 13) | — |

### Reading and checks

| Check | Rule | Failure |
|---|---|---|
| One brief | Exactly one `*Media_Brief*.xlsx` | `BRIEF_INVALID` |
| Brief layout | Required sheets, header rows and columns; numbers and dates parse; currency stated | `BRIEF_INVALID` |
| Brief budgets | IO budgets add to the total; line budgets add to their IO | `BUDGET_MISMATCH` |
| CSV encoding | UTF-8 (BOM allowed) | `DATA_INVALID` |
| CSV not empty | Header present | `DATA_INVALID` |
| Line-item source present | The creative file must exist | `DATA_INVALID` |
| DV360 footer | Text after the first blank line is cut; rows whose `Date` is not `YYYY-MM-DD` or `YYYY/MM/DD` are dropped and counted (`footer_rows_skipped`) | — |
| Columns for KPIs | First matching source column wins (`config/pivot_kpis_v1.json`); a KPI with missing columns is left out | — |

Not checked with named codes: column units, numeric types inside CSVs (cells are read as text then converted in `analytics/kpis.py`), and date ranges against the flight (DGV-04 Partial).

## 2. Excluded files and why

At selection every CSV is scanned with the upload rules (`platform_svc/src/platform_svc/services/pii.py`: emails, phone numbers, Luhn-valid card numbers, filled identifier columns). A flagged file is **excluded**: never read into a DataFrame, recorded in `optimization_inputs.excluded_files_json`, `uploads.pii_status = files_excluded`, `uploads.pii_findings`, and the `campaign_folder_selected` audit event (`api/routes.py`). The UI says "Files with personal data are left out and listed in the run".

Observed on 2026-12-11: `12_DV360_Change_History.csv` was excluded because the "Changed By" column holds email addresses (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md`, check 15). The brief workbook is never scanned or excluded (`doc/data/optimization_campaign_folder_v1.md` section 7).

## 3. KPI tables (database)

| Table (`optimization_svc/migrations/`) | One row per | Key fields |
|---|---|---|
| `optimization_inputs` | Folder selection | folder, brief file and hash, objective, manifest SHA-256, file count, excluded files |
| `optimization_input_files` | File read in a run | role, file SHA-256, rows, columns, footer rows skipped, `frame_uri` (CSV copy of the DataFrame in the object store) |
| `optimization_kpi_tables` | Run | objective, metric count, row count, view URI |
| `optimization_kpi_rows` | Dimension value x KPI | dimension key and value (`ALL` for totals), metric value, source row count, `is_default_all`, `in_llm_view` |
| `optimization_metric_availability` | Metric | (legacy campaign-folder design) |
| `optimization_analysis` | Run | analysis to date (pacing, KPI index, guardrails, code signal) |
| `optimization_memory` | Seed row or approval | situation, action, reasoning, verdict, checkpoint, KPI snapshot, `approved_by` |
| `optimization_run_summary` | Run (legacy `0001`) | — |

`in_llm_view`: the v1 pipeline writes `true` for every KPI row (`services/pipeline.py` `persist_pivots`), because every pivot row is part of the payload. Older rows from the earlier design can be `false` (evidence doc check 18: 1,074 of 1,560 rows in view).

## 4. What goes to the LLM (`services/payload.py` `build_payload`)

| Block | Content |
|---|---|
| `campaign` | Advertiser, vertical, market, objective, flight dates, currency |
| `analysis_to_date` | as_of, campaign, insertion orders, stages, line items, guardrails, working well, not working, code signal (all computed by code) |
| `dimension_pivots` | Per dimension: group-by columns, total, and rows with value, shares, spend, impressions, CTR, CPM, viewability, VCR, CPCV, vCPM, CPA, conversions, index vs total, line items |
| `dimension_highlights` | Code-picked best and worst values |
| `historical_memory` | Memory rows: id, brand, domain, subdomain, market, objective, checkpoint, pacing, KPI snapshot, situation, action, reasoning, outcome, verdict, planner notes, source. **`approved_by` is not sent** |
| `playbook_text` | Playbook text, capped at 60,000 characters |
| `constraints` | Total budget, fixed spend to date, remaining budget, days left, line item ids, baseline allocation, step guideline, verdict levels, reasoning line range, `new_line_items_allowed: false`, `approval_required: true` |
| Chat only | Current plan, last 10 messages, the planner's message |

Raw CSV rows are not sent; only aggregated pivots and code results. No user ids or names are sent, except any text a planner types in chat.

## 5. Outputs

- `plan_v<n>.json` in `<env>/optimization/output/<run_id>/`, with `plan_versions` and four `reasoning_traces` rows per version.
- Prompts and responses: `<env>/optimization/output/<run_id>/llm/`, rows in `llm_calls`.
- After approval: `optimization_final_plan_<run_id>.xlsx` and one `optimization_memory` row (`source = pipeline`).
- APIs for inspection: `GET .../runs/{run_id}/pivots`, `/analysis`, `/trace`, `/memory`; `GET /api/optimization/v1/memory`.

## 6. Data-flow summary with privacy notes

| # | From | To | Data | Privacy note |
|---|---|---|---|---|
| 1 | Server folder | optimization_svc | Brief and CSVs | Read in place; manifest and file hashes recorded |
| 2 | optimization_svc | `uploads`, `optimization_inputs`, `audit_events` | Selection, findings, exclusions | Findings hold column names and counts, not values |
| 3 | optimization_svc | Object store, KPI tables | DataFrame copies, pivots, analysis | Tenant folder per environment |
| 4 | optimization_svc | LLM provider | Aggregates, memory, playbook, chat | Leaves the Dentsu boundary for external providers; terms not on file (LEG-04) |
| 5 | Planner | Chat | Free text | Not scanned |
| 6 | Approval | Export and memory | Excel file, memory row | Memory row holds the approver's username; shared only within the same environment (seed rows are shared) |

## Gaps and open actions

1. Scan the brief workbook too. Owner: optimization developer.
2. Named checks for units, numeric types and date ranges (DGV-04). Owner: optimization developer.
3. No small-cell rule before aggregates reach the model (PRV-08). Owner: data protection lead.
4. With the `.env.example` root, only folders directly under `CAMPAIGN_FOLDERS_ROOT` (DS01 simplified and DS02 on this machine, 2026-12-11) can be selected; other configured campaigns return `NOT_FOUND` until the root points at the full set. Owner: platform developer.
5. No retention rule for DataFrame copies, prompts and responses.
