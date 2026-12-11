# Data dictionary v1

Status: **Reference, derived from the code on 2026-12-11.** Business meaning of every field of the two plan documents,
the optimization analysis, the memory tables, the trace relations and the pivot KPI definitions.

Sources: `strategy_svc/src/strategy_svc/services/plan.py` (`assemble`), `optimization_svc/src/optimization_svc/services/proposal.py`
(`assemble`, `OUTPUT_CONTRACT`), `optimization_svc/src/optimization_svc/analytics/` (`pacing.py`, `pivots.py`, `kpis.py`),
`optimization_svc/src/optimization_svc/services/memory.py`, `optimization_svc/config/pivot_kpis_v1.json`,
`platform_svc/src/platform_svc/services/plan_runs.py` (`save_version`). Real examples:
[../api/api_payload_samples_v1.md](../api/api_payload_samples_v1.md). Tables: [07_data_model_erd.md](07_data_model_erd.md).

## 1. How to read this dictionary

| Column | Meaning |
|---|---|
| By | **Code** = computed by Python, deterministic. **Model** = written by the LLM. **Model → code** = the model proposes, code normalises, rescales or checks it. **Config** = from a configuration file or environment variable. **Platform** = set by the run engine |
| Layer | The four-layer rule: **O** observed (facts and data seen), **A** analysed (calculations), **P** proposed (the recommendation and its numbers), **J** justified (why, assumptions, confidence, risks). **—** = metadata, not a layer |

Rules that hold for both plan documents:

- The plan document is stored as JSON in the object store (`plan_versions.plan_uri`), one file per version. Its four
  `layers` are also copied to `reasoning_traces` (one row per layer).
- Money is set by code. The model never sets the total budget, the money already spent, or any total.
- Observed performance (`analysis_to_date`, `layers.observed`) and projections (`projections`) are separate keys.
- `validation` is always written by code at save time (`checked_by = "code"`).

## 2. Common envelope (both documents)

| Field | Type | Meaning | By | Layer |
|---|---|---|---|---|
| `schema_version` | string | `strategy_plan.v2` or `optimization.v1` | Code | — |
| `use_case` | string | `strategy` or `optimization` | Code | — |
| `plan_meta.plan_id` | string | `pln_...`, new for every version | Code | — |
| `plan_meta.run_id` | string | Run of this plan | Platform | — |
| `plan_meta.version` | int | 1, 2, ... (set at save) | Platform | — |
| `plan_meta.parent_version` | int \| null | Version the chat change started from | Platform | — |
| `plan_meta.change_request` | string \| null | First 200 characters of the chat message that produced this version | Platform | — |
| `plan_meta.created_at` | string | When assembled | Code | — |
| `plan_meta.provider` | object | `{name, model, fallback, prompt_version}` of the call that produced the body | Code | — |
| `plan_meta.source_upload` | object | Upload id, file or folder name, sha256 (strategy: `storage_uri`; optimization: `dataset_id`) | Code | O |
| `budget.total` | number | Client total budget | Code | O |
| `budget.allocated` | number | Money placed by the plan (optimization: spend to date + new remaining) | Code | P |
| `budget.unallocated` | number | `total − allocated` | Code | A |
| `budget.within_budget` | bool | `allocated <= total + 0.5` | Code | A |
| `budget.currency` | string | Brief currency | Code | O |
| `projections[]` | `{metric, value, basis}` | Projected outcomes, each with its basis labelled as an assumption | Model | P (projection, kept apart from observed) |
| `layers.observed / analysed / proposed / justified` | object | The four layers (detailed per document below) | see below | O / A / P / J |
| `validation.schema_valid` | bool | Always true when saved (invalid model bodies are never assembled) | Code | — |
| `validation.budget_check` | bool | No blocking budget failure | Code | A |
| `validation.grounding_check` | bool | Strategy: total budget cell not changed. Optimization: always true | Code | A |
| `validation.warnings[]` | string | Non-blocking findings (rescale, step size, guardrails, citations, justification length) | Code | A |
| `validation.checked_by` | string | `code` | Code | — |

## 3. Strategy plan document (`strategy_plan.v2`)

Channels and stages come from config (`STRATEGY_CHANNELS` default `search,social,programmatic`;
`STRATEGY_FUNNEL_STAGES` default `awareness,consideration,conversion`), giving a 3 x 3 insertion-order matrix with
`STRATEGY_LINES_PER_IO` (default 2) line items each.

| Field | Type | Meaning | By | Layer |
|---|---|---|---|---|
| `campaign.{brand, domain, subdomain, objective, market, currency}` | string | Brief profile read from label/value cells | Code | O |
| `budget.source_cell` | string | Cell the total budget came from, for example `IO Summary!B15` | Code | O |
| `split_journey.client` | `{search, social, programmatic, basis}` | The client's channel split as read from the brief, normalised to 100 | Model → code | O |
| `split_journey.ai_initial` | `{channel: pct}` | Channel split of version 1 (kept across chat versions) | Code | A |
| `split_journey.current` | `{channel: pct}` | Channel split of this version | Code | P |
| `split_journey.ai_initial_reasoning` | `{channel: text}` | The model's reasoning for each version-1 channel total (from `matrix_justification.total_<channel>`); kept across chat versions in run params | Model → code | J |
| `split_journey.current_reasoning` | `{channel: text}` | The model's reasoning for each channel total of this version; shown on hover next to the number | Model → code | J |
| `split_journey.stage_reasoning` | `{stage: text}` | The model's reasoning for each funnel-stage total of this version | Model → code | J |
| `split_journey.confidence_score` | number 0–100 or null | Closeness of the proposed channel split to the client split: 100 minus half the summed absolute gap in points. Null when the client split is empty. Display bands from `VITE_CONFIDENCE_HIGH` / `VITE_CONFIDENCE_MEDIUM` | Code | A |
| `layers.justified.split_reasoning` | `{channels, stages}` | Same reasoning as above, so it is also written to `reasoning_traces` (run_id, plan_version, layer `justified`); the user is `runs.created_by`, the model call is in `llm_calls` | Code | J |
| `channel_split[]` | `{channel, share_pct, amount, role}` | Row totals of the matrix; `role` = `lead` for the largest channel, else `support` | Code | P |
| `matrix.pct.<channel>.<stage>` | number | Cell percent, 2 decimals, the 9 cells add to exactly 100 (rounding goes to the largest cell) | Model → code | P |
| `matrix.budget.<channel>.<stage>` | number | Cell budget = total x pct, adds to the total exactly | Code | P |
| `matrix.row_totals_pct / col_totals_pct` | object | Channel and stage totals (percent) | Code | P |
| `matrix.row_totals_budget / col_totals_budget` | object | Channel and stage totals (money) | Code | P |
| `matrix_explanations[]` | `{element, label, kind, pct, budget, justification}` | 15 entries: 9 cells (`kind = cell`), 3 channel totals, 3 stage totals. `justification` 3 to 6 sentences | pct/budget Code; justification Model | J |
| `insertion_orders[].io_id` | string | `IO-<CHANNEL>-<STAGE>` | Code | P |
| `insertion_orders[].{io_key, channel, stage, name, pct, budget, status}` | mixed | One IO per matrix cell; `status` = `funded` or `not funded` (budget 0) | Code | P |
| `insertion_orders[].line_items[].line_item_id` | string | `LI-<CHANNEL>-<STAGE>-<n>` | Code | P |
| `...line_items[].{name, geography, device, creative, kpi}` | string | Line item design (split by geography, device, creative) | Model | P |
| `...line_items[].share_of_io_pct` | number | Share of the IO budget, normalised to 100 inside the IO | Model → code | P |
| `...line_items[].budget` | number | IO budget x share; lines add to the IO budget exactly | Code | P |
| `...line_items[].justification` | string | 3 to 6 sentences, domain reasoning | Model | J |
| `refined_brief.file`, `refined_brief.sheets[]` | string | Brief file and its worksheet names | Code | O |
| `refined_brief.cell_changes[].{sheet, cell}` | string | Brief cell the model wants to change (dropped with a warning if the sheet or cell does not exist or is empty) | Model → code | P |
| `...cell_changes[].old_value` | any | Value read from the file by code | Code | O |
| `...cell_changes[].new_value` | any | New value; keeps the number type of the original cell | Model → code | P |
| `...cell_changes[].reasoning` | string | 3 to 6 sentences | Model | J |
| `...cell_changes[].touches_total_budget` | bool | The cell is the brief's total budget cell (blocking `BUDGET_CHANGED`) | Code | A |
| `memory.{basis, domain_value, domains, campaigns[], benchmark}` | object | Historical campaigns fetched by domain match from `STRATEGY_MEMORY_FILE` (Excel, not a DB table), and their average allocation matrix | Code | O (campaigns), A (benchmark) |
| `layers.observed` | object | `brief_file`, `sheets` (rows, columns, non-empty cells), `profile`, `profile_sources`, `memory` (basis, domains, campaign ids), `playbook` (file, slides, chars) | Code | O |
| `layers.analysed` | object | `memory_benchmark_pct`, `client_split_pct`, `ai_initial_split_pct`, `current_split_pct`, `change_vs_client_points`, `stage_totals_pct`, `budget_check` text, `cells_changed_in_brief`, optional `planner_channel_totals` | Code | A |
| `layers.proposed` | object | `summary` (required), `highlights[]` (shown in the approval dialog, first 5) and any other keys the model adds | Model | P |
| `layers.justified` | object | `reasoning` (required), `assumptions`, `confidence`, `risks`, `what_would_change`, `memory_campaigns_cited`, `playbook_slides_cited`, optional `evidence_summary` | Model | J |

Blocking checks (`plan.checks`): matrix not 100% or allocated above total → `BUDGET_EXCEEDED`; line items not adding
to the IO → `BUDGET_EXCEEDED`; total budget cell changed → `BUDGET_CHANGED`. Warning: justifications outside 3 to 6
sentences.

## 4. Optimization plan document (`optimization.v1`)

Code computes every number; the model writes the narrative, the verdict, the reasoning and a proposed new remaining
budget per line item, which code rescales to the remaining budget exactly.

### 4.1 Top-level blocks

| Field | Type | Meaning | By | Layer |
|---|---|---|---|---|
| `campaign.{advertiser, brand, vertical, subdomain, market, currency, objective, campaign_name, campaign_id, flight_start, flight_end, flight_days, dataset_id}` | mixed | Campaign facts from the media brief (`platform_svc/services/brief.py`) | Code | O |
| `budget.spent_to_date` | number | Sum of line item spend to date (line item source file) | Code | O |
| `budget.remaining` | number | `max(total − spent_to_date, 0)` | Code | A |
| `analysis_to_date` | object | Analysis to date (section 5) | Code | O + A |
| `dimension_pivots.<creative\|device\|geography>` | object | One pivot per dimension file (section 7.3) | Code | A |
| `dimension_highlights[]` | `{dimension, kpi, rank, value, kpi_value, file_total, index_vs_total, share_of_spend}` | Best and worst value per dimension and KPI among values with at least 3% of spend, listed when best and worst differ by 0.05 or more in index | Code | A |
| `analysis_summary.summary_lines[]` | string | 4 to 8 lines: budget used and left, pacing, splits, KPI results with numbers | Model | A (narrative of code numbers) |
| `analysis_summary.working_well[] / not_working[]` | `{item, evidence}` | What works and what does not, with numbers | Model | A |
| `verdict.level` | string | `very_necessary`, `can_optimize`, `no_need` | Model | P |
| `verdict.label` | string | `Very necessary`, `Can optimize`, `No need to optimize` | Code | P |
| `verdict.headline` | string | One sentence | Model | P |
| `verdict.code_signal` | string | Verdict the code rules give (section 5.6) | Code | A |
| `verdict.agrees_with_code` | bool | `level == code_signal` (a mismatch adds a warning) | Code | A |
| `reasoning.lines[]` | string | 5 to 10 lines (`OPTIMIZATION_REASONING_MIN_LINES` / `_MAX_LINES`), each with KPI numbers | Model | J |
| `reasoning.playbook_refs[]` | string | `Slide N: rule` citations of the playbook | Model | J |
| `reasoning.memory_refs[]` | string | `memory_id`s cited; ids not supplied to the model give a warning | Model → code | J |
| `reasoning.{assumptions[], confidence, risks[], what_would_change[]}` | mixed | Labelled assumptions, `high`/`medium`/`low`, risks, what would change the answer | Model | J |
| `proposal.remaining_budget` | number | Money to place (= `budget.remaining`) | Code | P |
| `proposal.days_remaining` | int | Flight days left | Code | A |
| `proposal.insertion_orders[]` | object | Re-allocation per IO and line item (section 4.2) | Code + Model | P |
| `proposal.stage_split[]` | `{stage, baseline_remaining, new_remaining, baseline_share_pct, new_share_pct}` | Remaining budget per funnel stage before and after | Code | P |
| `proposal.dimension_actions[]` | `{dimension, value, change, evidence}` | Bid adjustments, exclusions, rotation weights inside existing line items | Model | P |
| `proposal.rescale_factor` | number | `remaining / sum(model amounts)`; a gap above `OPTIMIZATION_RESCALE_WARN_PCT` (1%) adds a warning | Code | A |
| `memory_used.{basis, rows[]}` | object | Memory rows given to the model (section 6.1 fields) and how they were matched | Code | O |
| `playbook.{file, slides, chars, chars_sent}` | object | Playbook read (`OPTIMIZATION_PLAYBOOK_FILE`), capped at `OPTIMIZATION_PLAYBOOK_MAX_CHARS` | Code | O |
| `guardrails[]` | object | Same as `analysis_to_date.guardrails` | Code | A |
| `planner_inputs[]` | string | Chat messages that produced regenerated versions (first 1000 characters each); absent on version 1 | Platform | O |

### 4.2 `proposal.insertion_orders[]` and their line items

| Field | Type | Meaning | By | Layer |
|---|---|---|---|---|
| `io_id`, `name`, `stage` | string | IO from the brief; stage by name keywords (section 5.2) | Code | O / A |
| `original_budget` | number | IO budget in the brief | Code | O |
| `spend_to_date` | number | IO spend so far | Code | O |
| `baseline_remaining` | number | Sum of line item baselines (`budget − spend`) | Code | A |
| `new_remaining` | number | Sum of the line items' new remaining | Code | P |
| `new_total_budget` | number | `spend_to_date + new_remaining` (written to the export as the new IO budget) | Code | P |
| `change_pct` | number | `(new − baseline) / baseline x 100` | Code | A |
| `line_items[].{line_item_id, name, type, stage, kpi, pacing_pct}` | mixed | Line item identity and its analysed KPI block | Code | O / A |
| `line_items[].{original_budget, spend_to_date, baseline_remaining}` | number | Brief budget, spend, `max(budget − spend, 0)` | Code | O / A |
| `line_items[].new_remaining` | number | Model amount x `rescale_factor`, rounded to cents; the rounding residual goes to the largest line. A line the model left out keeps its baseline (warning) | Model → code | P |
| `line_items[].new_total_budget` | number | `spend_to_date + new_remaining` | Code | P |
| `line_items[].change_pct` | number | Change against baseline; above `MAX_STEP_SIZE_PCT` (20) gives a warning | Code | A |
| `line_items[].share_of_remaining_pct` | number | `new_remaining / remaining x 100` | Code | P |
| `line_items[].settings_changes[]` | string | Bid, frequency cap, creative rotation or targeting changes | Model | P |
| `line_items[].reason` | string | 2 to 4 sentences with numbers (default "No change proposed; baseline kept.") | Model | J |

Blocking checks (`proposal.checks`, tolerance 0.5): `within_budget` false; IO new remaining not adding to the
remaining budget; line items not adding to their IO; a negative line → `BUDGET_EXCEEDED`. Warnings: brief vs data
as-of date, unknown or unsupported KPI, failing guardrails, rescale, step size, verdict vs code signal, `no_need` with
money moved (more than 1% of remaining), reasoning line count, missing playbook or memory citations.

### 4.3 Four layers of `optimization.v1`

| Layer | Content | By |
|---|---|---|
| `observed` | `dataset {folder, manifest_sha256, input_id, kpi_table_id, data_range}`, `source_files[] {file, role, sha256, rows, footer_rows_skipped, dataframe_id, date_range}`, `as_of`, `brief {total_budget, insertion_orders, line_items, guardrails}` (with source sheet and row), `delivery_to_date[]` per line item, `memory_rows[]` ids, `playbook {file, slides, chars}` | Code |
| `analysed` | `campaign_pacing` (spend, expected, pacing %, status, remaining, required daily spend, trailing average, projected end % of budget), `line_items[]` (pacing, KPI index to date and trailing, KPI status), `stages`, `guardrails`, `dimension_highlights`, `code_signal` | Code |
| `proposed` | `summary` (verdict headline), `verdict`, `highlights[]` (verdict, one line per IO, spend and re-allocation; first 5 go to the approval dialog), `allocation[] {io_id, name, new_remaining, new_total_budget}`, `dimension_actions`, `constraints[]` (total unchanged, spend fixed, allocations add to remaining, no change pushed to DV360 without approval) | Code from model body |
| `justified` | `why[]` (reasoning lines), `playbook_refs`, `memory_refs`, `assumptions`, `confidence`, `risks`, `what_would_change` | Model |

### 4.4 Model output contract (`OUTPUT_CONTRACT`, prompt `optimization.v3`)

The model returns one JSON object with `analysis_summary`, `verdict`, `reasoning`, `proposal` (`line_items[]` with
`line_item_id`, `new_remaining_budget`, `settings_changes`, `reason`; `dimension_actions[]`) and `projections`. It is
rejected (one repair retry, then `needs_review` `LLM_INVALID_OUTPUT`) when a block is missing, `verdict.level` is not
one of the three levels, the headline is empty, fewer than 2 summary lines, fewer than `max(min_lines − 2, 3)` reasoning
lines, `proposal.line_items` empty, a line item id not in the brief, or an amount missing or negative. The model input
(`services/payload.py`) holds only aggregates: campaign facts, analysis to date, pivot rows, highlights, memory rows of
the same domain, playbook text and constraints (`new_line_items_allowed = false`, `approval_required = true`).

### 4.5 Chat turn (both services)

| Field | Type | Meaning | By |
|---|---|---|---|
| `reply` | string | Answer to the planner | Model |
| `layers.{observed, analysed, proposed, justified}` | string[] | The answer in four layers (schema `platform_svc/schemas/chat_response_schema_v1.json`) | Model |
| `regenerate_plan` (model only) | bool | The planner asked for a change | Model |
| `plan` (model only) | object \| null | New body, assembled and checked like the first one | Model → code |
| `regenerated`, `plan_version` (API) | bool, int | Whether a new version was saved, and the version current after the turn | Platform |
| `warnings` (API) | string[] | Check warnings, or `invalid_chat_output`, or the reasons a new body was not used | Code |

## 5. Optimization analysis to date (`analysis_to_date`, table `optimization_analysis`)

Computed by `analytics/pacing.py` from the line item pivot and the day pivots of the line item source file
(`OPTIMIZATION_LINE_ITEM_SOURCE`, default the creative file), the SDF line item settings and the brief.

### 5.1 `as_of`

| Field | Meaning | Rule |
|---|---|---|
| `data_start`, `data_end` | First and last date in the data | From the day pivot |
| `brief_as_of_date` | As-of date written in the brief | Warning when it differs from `data_end`; the data date is used |
| `flight_start`, `flight_end`, `flight_days` | Flight from the brief | |
| `days_elapsed` | Days of the flight covered by data | `min(data_end − flight_start + 1, flight_days)`, at least 0 |
| `days_remaining` | | `flight_days − days_elapsed` |
| `checkpoint_pct` | Share of the flight elapsed | `days_elapsed / flight_days x 100` |
| `trailing_days[]` | Dates of the trailing window | Last `OPTIMIZATION_TRAILING_DAYS` (default 3) dates |

### 5.2 Pacing block (campaign, each IO, each stage, each line item)

| Field | Meaning | Formula |
|---|---|---|
| `budget` | Budget of the object | Brief |
| `spend_to_date` | Spend so far | Sum of the spend column |
| `expected_spend_to_date` | Even pacing expectation | `budget x days_elapsed / flight_days` |
| `pacing_pct` | Pacing | `spend / expected x 100` (1 decimal) |
| `pace_status` | | `under` below `PACING_BAND_LOW_PCT` (90), `over` above `PACING_BAND_HIGH_PCT` (110), else `on_track`; `not_evaluated` when no expectation |
| `remaining_budget` | | `max(budget − spend, 0)` |
| `share_spent_pct` | | `spend / budget x 100` |
| Campaign only: `avg_daily_spend`, `trailing_avg_daily_spend`, `required_daily_spend`, `projected_end_spend_at_trailing_rate`, `projected_end_pct_of_budget` | Run rate | `spend / elapsed`; trailing spend / trailing days; `remaining / days_remaining`; `spend + trailing_avg x days_remaining`; that / budget x 100 |
| Campaign only: `currency`, `good_kpi_index`, `pacing_band_pct` | Settings used | Brief threshold or `KPI_GOOD_INDEX` (0.95); band from env |

Stage of an IO (`stage_for`): keywords in the IO name from `OPTIMIZATION_STAGE_KEYWORDS` (awareness `_uf_`, upper,
reach, awareness, brand; consideration `_mf_`, consideration, engage, mid; conversion `_lf_`, conversion, retarget,
perform, lower, leadgen, install). No hit: the campaign objective (consideration, conversion family, else awareness).
`stages[]` adds `io_ids`, `share_of_budget_pct`, `share_of_spend_pct`.

### 5.3 Line item fields

| Field | Meaning |
|---|---|
| `line_item_id`, `name`, `io_id`, `io_name`, `stage`, `type`, `channel` | Identity from the brief |
| pacing block (5.2) + `avg_daily_spend`, `trailing_avg_daily_spend` | Delivery pace |
| `kpi.{name, key, target, direction}` | Brief KPI, mapped to a pivot KPI key through `kpi_aliases` |
| `kpi.actual_to_date`, `kpi.actual_trailing` | KPI value over the flight so far and over the trailing days (ratios recomputed from summed columns) |
| `kpi.index_to_date`, `kpi.index_trailing` | `target / actual` (lower is better) or `actual / target` (higher is better) |
| `kpi.status` | `good` if index ≥ good threshold, `low` if below, `not_evaluated` if not computable |
| `delivery` | impressions, clicks, conversions, ctr, cpm, viewability, vcr, cpcv, vcpm, cpa (when available) |
| `viewability_guardrail` | `{metric, threshold, observed, status}` for non-CTV lines when the brief has a viewability guardrail |
| `frequency_cap_per_week` | From the brief |
| `settings` | SDF line item settings the model may change (bid strategy, frequency, pacing, creatives, targeting, brand safety, status) |
| `source` | Brief sheet and row |

### 5.4 Guardrails

`{metric, operator, threshold, applies_to, status, failing_line_items, source, note?}`. Only viewability is evaluated in
V1 (`pass`/`fail`/`not_evaluated`); every other guardrail is `not_evaluated` with a note.

### 5.5 `working_well[]`, `not_working[]`

`{line_item_id, fact, issues[]}`. Issues: KPI below target, pacing under or over, viewability below threshold, KPI trend
weakening (trailing index more than 0.05 below the to-date index).

### 5.6 `code_signal`

| Value | Rule |
|---|---|
| `very_necessary` | Any line with KPI index below `OPTIMIZATION_SEVERE_KPI_INDEX` (0.85), pacing more than `OPTIMIZATION_SEVERE_PACING_POINTS` (15) points outside the band, or a viewability guardrail failure |
| `can_optimize` | Otherwise, any `not_working` item or campaign pacing not `on_track` |
| `no_need` | Otherwise |

### 5.7 `optimization_analysis` row

Summary columns of the same document: `data_start`, `data_end`, `flight_days`, `days_elapsed`, `days_remaining`,
`total_budget`, `spend_to_date`, `expected_spend_to_date`, `pacing_pct`, `remaining_budget`, `code_signal`,
`line_item_count`, `guardrail_failures` (count of `fail`), `analysis_uri` (full JSON). Layer: A (code).

## 6. Memory

### 6.1 `optimization_memory` (table, optimization)

| Field | Meaning | Seed row | Pipeline row (on approval) | Layer when used |
|---|---|---|---|---|
| `memory_id` | Id | `OM-SEED-nnn` | `om_...` | O |
| `source` | Origin | `synthetic_seed` | `pipeline` | O |
| `environment_id`, `run_id`, `approval_id`, `plan_version` | Provenance | NULL | Approval context | — |
| `brand_name`, `company_name` | Brand and company | CSV | Campaign advertiser | O |
| `domain`, `subdomain` | Vertical used for matching | CSV | Brief vertical (`unknown` if none), subdomain | O |
| `market`, `objective`, `channel`, `campaign_name` | Campaign | CSV | Brief; channel `programmatic` | O |
| `period_start`, `period_end`, `flight_days` | Flight | CSV | Brief | O |
| `checkpoint_day`, `checkpoint_label` | When the decision was taken | CSV | `days_elapsed`, `day N of M` | O |
| `total_budget`, `currency`, `spend_to_date`, `pacing_pct` | Money at the checkpoint | CSV | Analysis campaign block | O |
| `kpi_snapshot` (`kpi_snapshot_json`) | KPI per line: `{line_item, kpi, target, actual, index, pacing_pct, line_type}` | CSV | Analysis line items | O |
| `situation` | What was seen | CSV | Day, spend, pacing + first 3 summary lines | O |
| `action_taken` | What was done | CSV | Verdict headline, budget moves of 0.05% or more, up to 5 dimension actions | P (past) |
| `reasoning` | Why | CSV | Reasoning lines joined | J (past) |
| `outcome` | Result after the action | CSV | NULL (not yet known) | O (past) |
| `planner_notes` | Planner input | NULL | All user chat messages of the run + `Approval comment: ...`, joined with ` \| ` | J (human) |
| `verdict_level` | Verdict | CSV | Approved verdict | P (past) |
| `approved_by`, `created_at` | Approver username, time | NULL, CSV | Approval | — |

Fetch (`fetch_similar`, at most `OPTIMIZATION_MEMORY_MAX_ROWS`, default 8): rows whose domain or subdomain equals the
brief vertical or subdomain (case-insensitive); if none, rows whose domain or subdomain words appear in the brief text.
Rank: same subdomain, same objective, nearest checkpoint day, pipeline rows before seed rows, newest. `basis` tells
which rule matched. The model sees `memory_id, brand_name, domain, subdomain, market, objective, checkpoint_label,
pacing_pct, kpi_snapshot, situation, action_taken, reasoning, outcome, verdict_level, planner_notes, source`.

### 6.2 Strategy historical memory (Excel file, not a table)

`STRATEGY_MEMORY_FILE` (default `strategy_svc/data/historical_memory_v1.xlsx`, sheet `historical_memory`), 50 synthetic
campaigns. Columns: `campaign_id, company_name, brand_name, domain, subdomain, market, objective, start_date, end_date,
duration_days, total_budget, currency, allocation_matrix_pct` (JSON 3 x 3), `top_kpis, kpi_results, learnings`.
Fetched by domain match (at most `STRATEGY_MEMORY_MAX_ROWS`, default 15) into `plan.memory`; its average matrix is the
`benchmark` (analysed layer).

## 7. Pivot KPI definitions (`optimization_svc/config/pivot_kpis_v1.json`, `pivot_kpis.v1`)

### 7.1 Standard columns (first matching source column wins, case-insensitive)

| Standard name | Source columns |
|---|---|
| `spend` | `Revenue (Adv Currency)`, `Media Cost (Advertiser Currency)`, `Total Media Cost (Advertiser Currency)` |
| `impressions` | `Impressions` |
| `clicks` | `Clicks` |
| `conversions` | `Total Conversions` |
| `measurable` | `Active View: Measurable Impressions` |
| `viewable` | `Active View: Viewable Impressions` |
| `starts` | `Starts (Video)` |
| `completes` | `Complete Views (Video)` |

Cells are converted to numbers (`1,234` → 1234, `96.37%` → 0.9637, blank → 0).

### 7.2 KPIs

A KPI is computed for a file only when every column it needs is present; otherwise it is listed in
`unavailable_kpis` with the missing columns. Sums are added per pivot row; ratios are computed from the summed
columns, never averaged. A zero denominator gives `null`.

| Key | Label | Kind | Formula | Direction |
|---|---|---|---|---|
| `spend` | Spend | sum | Σ spend | neutral |
| `impressions` | Impressions | sum | Σ impressions | neutral |
| `clicks` | Clicks | sum | Σ clicks | neutral |
| `conversions` | Conversions | sum | Σ conversions | neutral |
| `viewable` | Viewable impressions | sum | Σ viewable | neutral |
| `starts` | Video starts | sum | Σ starts | neutral |
| `completes` | Complete views | sum | Σ completes | neutral |
| `ctr` | CTR | ratio | clicks / impressions | higher is better |
| `cpm` | CPM | ratio | spend / impressions x 1000 | lower is better |
| `cpc` | CPC | ratio | spend / clicks | lower is better |
| `cpa` | CPA | ratio | spend / conversions | lower is better |
| `cvr` | Conversion rate (per click) | ratio | conversions / clicks | higher is better |
| `viewability` | Viewability | ratio | viewable / measurable | higher is better |
| `vcpm` | vCPM | ratio | spend / viewable x 1000 | lower is better |
| `vcr` | Video completion rate | ratio | completes / starts | higher is better |
| `cpcv` | CPCV | ratio | spend / completes | lower is better |
| `cpv` | CPV (view = complete view) | ratio | spend / completes | lower is better |

Brief KPI name aliases (`kpi_aliases`): video completion rate, completion rate → `vcr`; cost per completed view → `cpcv`;
cost per view → `cpv`; viewable cpm → `vcpm`; click-through rate → `ctr`; cost per acquisition, cpl, cost per lead,
cpi, cost per install → `cpa`; conversion rate → `cvr`; plus each key itself.

### 7.3 Dimension pivot (`dimension_pivots.<dim>`)

| Field | Meaning |
|---|---|
| `dimension`, `file_name` | Dimension and its CSV (`OPTIMIZATION_DIMENSION_FILES`: `*Creative*.csv`, `*Device*.csv`, `*Geography*.csv`) |
| `group_by[]` | Dimension columns (`OPTIMIZATION_DIMENSION_COLUMNS`: creative = Creative, Creative Size, Creative Type; device = Device Type, Environment; geography = Country, Region). Dimensions are never crossed |
| `kpis[]`, `unavailable_kpis[]` | KPIs computed for this file, and those it cannot support |
| `total` | KPI values over the whole file |
| `rows[].value`, `rows[].keys` | Group label (keys joined with ` \| `) and the key per column |
| `rows[].row_count` | Source rows in the group |
| `rows[].<kpi>` | KPI values of the group |
| `rows[].line_items[]` | Line items in the group (names when 3 or fewer, else `N line items`) |
| `rows[].share_of_spend`, `share_of_impressions` | Group sum / file sum |
| `rows[].index_vs_total.<kpi>` | Ratio KPIs only: `value / total` (higher is better) or `total / value` (lower is better); above 1 = better than the file |

Stored per run as `pivots/pivot_<dim>.csv`, `pivot_line_item.csv`, `pivot_day.csv` and `pivots/pivots.json` in the
object store, and as rows of `optimization_kpi_rows` (one per KPI and value, plus one `ALL` row per KPI and file).

## 8. Trace relations (`trace_links`)

| Source type | Relation | Target type | Written when | Service |
|---|---|---|---|---|
| run | `uses_input` | upload | `POST /runs` | both |
| upload | `selected_input` | optimization_input | Pipeline start | optimization |
| optimization_input | `contains_file` | dataframe | Each CSV read | optimization |
| kpi_table | `derived_from` | dataframe | Pivots stored | optimization |
| run | `used_memory` | optimization_memory | Memory fetched | optimization |
| kpi_table | `input_to_llm` | llm_call | First proposal calls | optimization |
| plan_version | `produced_by` | llm_call | Each saved version | optimization |
| plan_version | `cites_memory` | optimization_memory | Each saved version | optimization |
| chat_message | `replied_to` | chat_message | Each chat turn (user → assistant) | both |
| conversation (`conv-<run_id>`) | `replied_with` | chat_message | Each chat turn | both |
| chat_message | `answered_by` | llm_call | Each chat turn | both |
| chat_message | `created_version` | plan_version | Chat turn that regenerated | both |
| plan_version | `approved_as` | approval | Approval | both |
| approval | `exported_as` | export (file name) | Approval | both |
| approval | `added_memory` | optimization_memory | Approval (`on_approved`) | optimization |

The strategy service writes only the shared links (run, chat, approval); its plan versions are not linked to their
LLM calls. The trace endpoint exists only on the optimization API.
