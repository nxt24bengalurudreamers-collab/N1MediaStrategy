# Optimization input: campaign folder, KPI table, proposal and traceability (V1)

> **Superseded 2026-12-11 by optimization v1 (decision D-076).** Current design: `doc/data/optimization_v1_pipeline.md`; flows: `doc/flowDetails/optimization_v1_flow.md`, `doc/flowDetails/optimization_v1_review_memory_flow.md`. Kept for history; the daily-file, quadrant and KPI-table code it describes was removed.

Status: **Implemented** (owner instruction I-53, 2026-12-10; decisions D-052 to D-056). The code follows this page. Flow: `doc/flowDetails/optimization_run_flow.md`. Config: `optimization_svc/config/kpi_catalogue.json`.

## 1. What changes from the daily-file design

| Item | Before (D-036) | Now (D-052) |
|---|---|---|
| Input | One DV360 daily CSV uploaded by the user | One **campaign folder** from the server-side data root. It holds the media brief (`*Media_Brief*.xlsx`) and flat CSV files |
| Who chooses | Upload dialog | The user picks a campaign folder in the Optimization tab, then runs it |
| Data read | Daily file only | Every CSV in the folder becomes a DataFrame. The daily line-item file is still used for pacing and quadrants |
| KPIs | Five fixed KPIs in `kpi_definitions.json` (pacing, index, quadrant) | A **brute-force** set: every metric whose columns exist in some file is computed. The config says which metrics suit each objective |
| Output of the model | Budget actions | Insertion orders and line items (the proposal), plus the actions that explain the change |
| Download | Plan workbook | Insertion orders and line items first, then the plan sheets |

## 2. Steps

1. **Select folder.** `GET /api/optimization/v1/campaign-folders` lists folders with a brief. `POST /api/optimization/v1/campaign-folders/{folder_id}/select` checks every CSV with the PII scan, hashes every file, and writes the `uploads` row (storage URI is the folder path) and `optimization_inputs`. Returns `upload_id`.
2. **Run.** `POST /api/optimization/v1/runs` with `upload_id` and `use_case_id`, as before.
3. **Extracting data.** The brief is read with `platform_svc.services.brief.parse_brief` (objective, budgets, line items, guardrails). Every CSV is read into a DataFrame. Each frame gets a `dataframe_id`. Its content is written to the run output folder as CSV (`input_frames/<dataframe_id>.csv`). A DV360 export footer (blank line, then metadata) is cut off, and total rows are dropped.
4. **Building pivots.** Unchanged for the daily-line-item file (line item, day, channel).
5. **Analysing.** Unchanged pacing, quadrant and envelope on the daily-line-item file. Then the **KPI engine** (section 3) builds the KPI table and the metric availability list.
6. **Calling LLM.** The payload is the balanced view of the KPI table (section 4), the budget constraints, the objective and the suggested metrics.
7. **Parsing and validating.** Plan contract v1 (`plan.v1`, `use_case` optimization). The model returns `insertion_orders` (with line items) and `actions`. Code checks budgets, step size, grounding and the IO and line totals (section 5).
8. **Review and approval.** Chat as before. Approval writes the workbook: insertion orders and line items sheets first.

## 3. KPI catalogue and brute-force computation

`optimization_svc/config/kpi_catalogue.json` holds three lists.

- **fields**: logical fields (for example `clicks`, `video_starts`) with the column names each one may have, in preference order. Matching ignores case and extra spaces.
- **metrics**: key, label, formula, numerator field, denominator field, scale, direction, optional `aggregation` (`sum` or `last_per_line_item` for cumulative columns such as unique reach), and the `objectives` it suits.
- **objectives**: for each objective (awareness, consideration, conversion, lead_gen, app_installs, video_views), the suggested metrics and the primary metric. The model is told these as a suggestion. It may use any computed metric.
- **dimensions**: grouping columns (age, gender, country, region, device, environment, exchange, inventory source, creative, time of day, line item, insertion order), with their candidate column names.

Algorithm, run for every frame and every metric:

1. Resolve each field of the metric to a column in the frame. If any field is missing, record `missing_columns` (with the missing field names) and move on.
2. Compute the **total** (dimension `all`, value `all`). Sum the numerator and denominator, then divide and apply the scale. Ratios are never averaged.
3. For each grouping dimension the frame has, group by it. Keep the top 50 groups by denominator. Record the other groups in one `other` row.
4. A zero denominator gives status `zero_denominator`, not a value.

If a dimension is not in a file, the rows from that file use dimension `all`. Missing breakdowns therefore show as `all`, as the owner asked, and the model sees that the breakdown was not available.

The brute-force run produces one table with all computable metrics for all files. The objective only decides which rows the model is told to prefer.

## 4. Balanced view for the model

The model does not receive the full table. The view has:

- every computed metric's campaign total (dimension `all`), from the highest-priority file that has it (file role order in the catalogue),
- for each dimension, the top 5 groups by denominator from each file that has it,
- the metric availability list (computed, missing columns, zero denominator), with suggested metrics for the objective marked,
- the reference facts: objective, budgets, remaining budget, horizon, step size limit, current insertion orders and line items.

Each row has a `kpi_row_id`. The model cites those ids, as it cites observed and analysed ids today. Numbers come from code only.

## 5. Plan output: insertion orders and line items

`plan.v1` with `use_case` = `optimization`:

- `insertion_orders`: one entry per insertion order from the brief. Each has `io_id`, `name`, `budget` (sum of its line items' horizon budgets), `pacing`, `status` (`existing`, `resized` or `proposed`) and `line_items`. Each line item has `line_item_id`, `name`, `channel`, `platform`, `type`, `budget` (horizon amount), `status`, `kpi` (name, target, direction), `frequency_cap_per_week`, `start_date`, `end_date` (the horizon) and `basis` (`brief` or `assumption`). A new line item uses an id starting `PROP-` and basis `assumption`.
- `actions`: one per line item that changes, with `from_amount` (prior run rate in the horizon), `to_amount`, `change_pct` and the quadrant.

Checks (code, `services/checks.py`):

| Check | Blocking | Code |
|---|---|---|
| Horizon total within the remaining budget (tolerance 0.5) | yes | `BUDGET_EXCEEDED` |
| Each budget move within the step size (20 percent plus rounding) | yes | `STEP_SIZE_EXCEEDED` |
| Tracking broken: no budget move on that line | yes | `TRACKING_FIRST` |
| Every line item id is in the brief or the diagnosis, or is a `PROP-` id | yes | `GROUNDING_FAILED` |
| Sum of insertion order budgets equals the sum of line budgets equals the actions total | yes | `GROUNDING_FAILED` |
| Guardrail failures and a short window | no (warnings) | — |

## 6. Traceability (D-054)

Every object a decision depends on has an ID, and each dependency is one row in `trace_links`. Typed tables give the detail.

| Table | Owner | Key | Holds |
|---|---|---|---|
| `uploads` (existing) | platform | `upload_id` | Folder selection: folder path, manifest sha256, PII status |
| `optimization_inputs` | optimization | `input_id` | Who selected which folder, when; brief file name and sha256; objective; manifest sha256 |
| `optimization_input_files` | optimization | `dataframe_id` | One row per CSV or brief sheet: file name, file sha256, role, rows, columns, usable metrics, frame URI |
| `optimization_kpi_tables` | optimization | `kpi_table_id` | One per run analysis: input, objective, metric count, row count, LLM view URI |
| `optimization_kpi_rows` | optimization | `kpi_row_id` | Every computed row: metric, source dataframe, dimension, value, numerator, denominator, rows used, default flag, whether it is in the LLM view |
| `optimization_metric_availability` | optimization | `availability_id` | Per metric and file: computed, missing columns, zero denominator; suggested for the objective |
| `trace_links` | platform | `link_id` | Generic provenance edges (below) |
| `llm_calls` (existing) | platform | `llm_call_id` | Prompt and response files, provider, model, fallback |
| `plan_versions`, `approvals` (existing) | platform | `plan_version_id`, `approval_id` | Plan versions and approvals |

Relations written to `trace_links` (source → target). The conversation id is `conv-<run_id>`:

| Relation | Source | Target | Written by |
|---|---|---|---|
| `uses_input` | run | upload | run creation |
| `selected_input` | upload | optimization input | folder selection |
| `contains_file` | optimization input | dataframe | extracting data |
| `derived_from` | KPI table | dataframe | analysing |
| `input_to_llm` | KPI table | LLM call | calling LLM |
| `produced_by` | plan version | LLM call | saving a version |
| `replied_to` | chat message (user) | chat message (assistant) | chat turn |
| `replied_with` | conversation | chat message (assistant) | chat turn |
| `answered_by` | chat message (assistant) | LLM call | chat turn |
| `created_version` | chat message (assistant) | plan version | chat turn that regenerates |
| `approved_as` | plan version | approval | approval |
| `exported_as` | approval | export file | approval |

A query for "how did we reach this plan" starts at the approval or the plan version, follows `produced_by` to the LLM call, `input_to_llm` to the KPI table, and `derived_from` to the dataframes. Each dataframe row links to its file SHA-256 and to the upload that selected it.

## 7. Limits (V1)

- Folders are read from the server folder `CAMPAIGN_FOLDERS_ROOT`. Uploading a folder from the browser is V2. In the cloud the folder must be in the object store (open item).
- A CSV that the PII scan flags is excluded from the run and recorded (D-055). The brief is never excluded.
- Dataframe contents are CSV files in the object store, not DB rows. The DB holds the metadata and the KPI rows.
- The `CTC`, `CTI` and `CTR` definitions in the catalogue are assumptions. They are in config and can be changed.
- The cost field defaults to `Revenue (Adv Currency)`, as in the dataset's ground-truth rules. `Total Media Cost` is the next candidate.
- `_answer_key` folders are never read (D-017).
- Plan contract: the optimization branch of `plan_schema_v1.json` now requires `insertion_orders` (D-056).
