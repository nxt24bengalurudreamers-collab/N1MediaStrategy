# Optimization v1 pipeline: programmatic mid-flight optimization

Status: **Accepted 2026-12-11 (owner instruction I-59: "no need to wait for my document approval, continue with the code").** Implemented in `optimization_svc`. Supersedes the daily-file, quadrant and brute-force KPI-table design in `doc/data/optimization_campaign_folder_v1.md` (decision D-076). Flow: `doc/flowDetails/optimization_v1_flow.md` (+ `.drawio`), review chat and memory: `doc/flowDetails/optimization_v1_review_memory_flow.md` (+ `.drawio`). Memory table: `doc/data/optimization_memory_v1.md`. Controls: `doc/governance/19_optimization_v1_controls.md`. API: `doc/api/09_api_contract.md`, samples `doc/api/api_payload_samples_v1.md`. Tables: `doc/data/07_data_model_erd.md`.

## 1. What it does

At a checkpoint in a running campaign (for example day 7, 10 or 15) the engine reads the strategy that was agreed (the media brief with its insertion orders and line items) and the delivery so far, and answers four questions:

| # | Block (UI and Excel) | Who produces it | Content |
|---|---|---|---|
| 1 | **Analysis to date** | Code computes every number; the model writes the narrative | Budget, spent, remaining, days elapsed and left, pacing for the campaign, each insertion order, each funnel stage (awareness, consideration, conversion) and each line item; each line item KPI against its brief target (to date and trailing days); guardrails; what works and what does not |
| 2 | **Is a strategy change necessary?** | Model, checked against a code signal | One of `very_necessary`, `can_optimize`, `no_need`, with a one-sentence headline |
| 3 | **Reasoning** | Model | 5 to 10 lines, each backed by KPI numbers, citing the playbook ("Playbook slide N") and historical memory rows (by `memory_id`); assumptions, confidence, risks, what would change the answer |
| 4 | **New assignment matrix** | Model proposes; code reconciles and totals | New remaining budget per line item (and so per insertion order and funnel stage), settings changes (bid, frequency cap, creative rotation, targeting) and dimension actions (geography, device, creative) |

Then a planner reviews it in the **review and approval chat** (adds client context or own judgement; the model explains or regenerates), approves, and receives the **optimized strategy file** (Excel). Each approval adds **one row to the historical optimization memory**, which later runs read.

Scope v1: **programmatic (DV360) only.** Strategy plans search, social and programmatic; optimization covers programmatic. No new line items in v1. The engine never writes to DV360 (G-hard rule): people apply approved changes.

## 2. Inputs (one campaign folder)

Selected on the server through `POST /api/optimization/v1/campaign-folders/{folder_id}/select` (PII scan of every CSV, sha256 of every file, manifest sha256). Test pack: `localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/DS01_NorthwindSnacks_US_Awareness_simplified` (root set by `CAMPAIGN_FOLDERS_ROOT`).

| File (glob, configurable) | Role | Read by | Used for |
|---|---|---|---|
| `*Media_Brief*.xlsx` (Office lock files `~$*` skipped) | Finalized media brief from the strategy pipeline: sheets `IO Summary`, `Insertion Orders`, `Line Items`, `Guardrails` | `platform_svc.services.brief.parse_brief` | Total budget, flight, objective, vertical (domain), IO and line budgets, KPI targets and directions, frequency caps, guardrails |
| `*SDF-InsertionOrders*.csv` | DV360 SDF insertion orders | `ingest.campaign_folder.sdf_settings` | IO settings (pacing, KPI type, budget segments) for the observed layer |
| `*SDF-LineItems*.csv` | DV360 SDF line items | same | Line settings the model may change: bid strategy and value, frequency, creative assignments, geography, viewability, inventory, audience, brand safety |
| `*Creative*.csv` | Dimension file: creative | `ingest.campaign_folder.read_csv_table` | Creative pivot; **line item source** for pacing and KPIs (it carries IO and line ids and every delivery metric) |
| `*Device*.csv` | Dimension file: device and environment | same | Device pivot |
| `*Geography*.csv` | Dimension file: country and region | same | Geography pivot |

DV360 report footers (blank line + `Report Time`, `Date Range`, ...) and total rows (no date) are cut and counted (`footer_rows_skipped`). Files flagged by the PII scan are excluded and never read. Other CSVs in the folder are ignored in v1.

## 3. Stages (UI stage strip)

| # | Stage key | Label | Success detail example (DS01) | Error exit |
|---|---|---|---|---|
| 0 | `uploading` | Selecting campaign folder | `stored: DS01_..._simplified` | 404 folder not enabled, 422 `BRIEF_INVALID` |
| 1 | `extracting_data` | Reading brief, SDF and dimension files | 2 IOs, 4 line items; creative 70, device 150, geography 280 rows | 422 `DATA_INVALID` (no line item source file), `BRIEF_INVALID`, `BUDGET_MISMATCH` → run `failed` |
| 2 | `building_pivots` | Building pivot tables | creative 7 values / 17 KPIs; device 6 / 12; geography 7 / 9 | internal error → `failed` |
| 3 | `analysing` | Analysing pacing and KPIs to date | day 10 of 30; spent 76,560.18 of 235,300 (97.6%); code signal very_necessary | — |
| 4 | `loading_context` | Loading playbook and historical memory | playbook 40 slides; memory 8 rows | 500 `PLAYBOOK_MISSING` → `failed` |
| 5 | `calling_llm` | Calling LLM | `openrouter, 10726 ms` | `LLMFailed` (timeout, auth, provider) → `failed` with the provider error code |
| 6 | `parsing_llm_output` | Parsing LLM output | verdict very_necessary; 5 reasoning lines; 4 line items | after one repair: `needs_review` `LLM_INVALID_OUTPUT` |
| 7 | `validating` | Validating proposal | `N warning(s)` | `needs_review` `BUDGET_EXCEEDED` (version saved as invalid) |
| 8 | `saved` | Saved | `plan v1 stored` | — |

The run executes in a background thread (`platform_svc.services.plan_runs.launch`); the UI polls `GET /runs/{run_id}` every second. A service restart marks queued or running runs `failed` `INTERRUPTED`.

## 4. Pivot tables (no cross-dimension merge, D-077)

One pivot per dimension file, grouped **only** by that file's dimension columns (`OPTIMIZATION_DIMENSION_COLUMNS`): creative by `Creative | Creative Size | Creative Type`, device by `Device Type | Environment`, geography by `Country | Region`. Geography is never crossed with device, creative, age or gender in v1.

KPI definitions are configuration (`optimization_svc/config/pivot_kpis_v1.json`, `OPTIMIZATION_PIVOT_KPIS_FILE`). A KPI is computed for a file only if every column it needs exists in that file; otherwise it is listed in `unavailable_kpis` with the missing columns. Sums are added per pivot row; **ratios are computed from summed columns, never averaged**.

| Key | Formula | Direction |
|---|---|---|
| spend, impressions, clicks, conversions, viewable, starts, completes | sum of the column (`Revenue (Adv Currency)` is spend) | — |
| ctr | clicks / impressions | higher is better |
| cpm | spend / impressions × 1000 | lower |
| cpc | spend / clicks | lower |
| cpa | spend / conversions | lower |
| cvr | conversions / clicks | higher |
| viewability | viewable / measurable | higher |
| vcpm | spend / viewable × 1000 | lower |
| vcr | complete views / video starts | higher |
| cpcv | spend / complete views | lower |
| cpv | spend / complete views (assumption: a YouTube view counts as a complete view; matches the DS01 target magnitude 0.031; Q-079) | lower |

Each pivot row also carries `share_of_spend`, `share_of_impressions` and `index_vs_total` per ratio KPI (> 1 is better than the file total, direction aware). `dimension_highlights` lists the best and worst value per dimension and KPI among values with at least 3% of spend, when they differ by 5% or more. Structural pivots from the line item source file: `pivot_line_item` (totals per IO and line item) and `pivot_day` (totals per day; per day and line item for the trailing window).

Stored: one CSV per pivot under `<env>/optimization/output/<run_id>/pivots/`, `pivots.json`, and the KPI values in `optimization_kpi_tables` + `optimization_kpi_rows` (`dimension_key` = dimension, `dimension_value` = value or `ALL`). DS01 check: every file adds to 76,560.18 USD.

## 5. Analysis to date (code, `analytics/pacing.py`)

| Measure | Rule |
|---|---|
| As-of date | Last date in the line item source file (the brief as-of date is compared; a difference is a warning) |
| Days elapsed, days remaining | `as_of − flight_start + 1`, capped to flight days; `flight_days − elapsed` |
| Expected spend to date | budget × elapsed / flight days (brief pacing rule: even) |
| Pacing % | spend to date / expected × 100; `on_track` inside `PACING_BAND_LOW_PCT`..`PACING_BAND_HIGH_PCT` (90..110), else `under` / `over` |
| Remaining budget | budget − spend (campaign, IO, line; never below 0) |
| Run rates | average daily spend to date; trailing `OPTIMIZATION_TRAILING_DAYS` (3) daily average; required daily spend = remaining / days left; projected end spend at trailing rate (labelled projection) |
| Funnel stage | Insertion order name keywords (`OPTIMIZATION_STAGE_KEYWORDS`), else the campaign objective |
| Line KPI | brief KPI name → pivot KPI key (`kpi_aliases`); actual to date and trailing; KPI index = target/actual (lower is better) or actual/target (higher); `good` when index ≥ brief threshold (else `KPI_GOOD_INDEX`, 0.95) |
| Guardrails | Viewability minimum per non-CTV line (from line viewability); IVT and brand safety `not_evaluated` (not in the v1 files) |
| Working / not working | Not working: KPI low, pacing off band, guardrail fail, or trailing index more than 0.05 below the to-date index. Working: KPI good and none of these |
| **Code signal** | `very_necessary` if a guardrail fails, a KPI index < `OPTIMIZATION_SEVERE_KPI_INDEX` (0.85) or a line is more than `OPTIMIZATION_SEVERE_PACING_POINTS` (15) points outside the band; `can_optimize` if anything does not work or the campaign is off pace; else `no_need` |

DS01 result: spend 76,560.18 of 235,300 (32.5%) at day 10 of 30, pacing 97.6% on track, remaining 158,739.82 over 20 days. All four KPIs beat target (indices 1.04 to 1.10); display viewability 66.3% fails the 70% minimum → code signal `very_necessary`.

Stored: `optimization_analysis` (one row per run), `analysis_to_date.json` in the run output folder.

## 6. Context: playbook and historical memory

- **Playbook**: the whole playbook text (`OPTIMIZATION_PLAYBOOK_FILE`, default the `.pptx` in `platform_svc/doc`), read slide by slide by `platform_svc.services.playbook`, capped at `OPTIMIZATION_PLAYBOOK_MAX_CHARS`. The model cites it as "Playbook slide N".
- **Historical memory**: table `optimization_memory` (details in `doc/data/optimization_memory_v1.md`). Seeded once with 50 synthetic checkpoints; rows of the same domain as the brief vertical are fetched (rank: same subdomain, same objective, nearest checkpoint day, newest), at most `OPTIMIZATION_MEMORY_MAX_ROWS` (8). Each fetched row is linked to the run (`trace_links` relation `used_memory`).

## 7. Model contract (prompt `optimization_plan.md`, version `optimization.v4`)

Payload (aggregates only, no raw rows, no personal data): `campaign`, `analysis_to_date`, `dimension_pivots`, `dimension_highlights`, `historical_memory`, `playbook_text`, `constraints` (total budget, fixed spend, remaining to allocate, days left, line item ids, `baseline_allocation`, step guideline, verdict levels, reasoning line range, no new line items, approval required), `output_contract`.

Answer (one JSON object):

```json
{
  "analysis_summary": {"summary_lines": ["4-8 lines"], "working_well": [{"item": "", "evidence": ""}], "not_working": [{"item": "", "evidence": ""}]},
  "verdict": {"level": "very_necessary | can_optimize | no_need", "headline": "one sentence"},
  "reasoning": {"lines": ["5-10 lines"], "playbook_refs": ["Slide N: ..."], "memory_refs": ["OM-SEED-005"],
                "assumptions": [], "confidence": "high | medium | low", "risks": [], "what_would_change": []},
  "proposal": {"line_items": [{"line_item_id": "449510515", "new_remaining_budget": 33985.0,
                               "settings_changes": ["Active View targeting 70%"], "reason": "+X CUR to this line from ... | -X CUR from this line to ... | Kept: ..., then 2-4 sentences"}],
               "dimension_actions": [{"dimension": "geography", "value": "US | Texas", "change": "+10% bid", "evidence": ""}]},
  "projections": [{"metric": "", "value": "", "basis": "assumption"}]
}
```

Checks on the answer (`services/proposal.py`):

| Check | Mode | Failure |
|---|---|---|
| Four blocks present, verdict level valid, headline, ≥ 2 summary lines, ≥ 3 reasoning lines, every proposal id known, amounts ≥ 0 | always | repair, then `needs_review` `LLM_INVALID_OUTPUT` |
| Every line item listed; amounts add to the remaining budget within `OPTIMIZATION_RESCALE_WARN_PCT` (1%) | strict (first answer) | one repair turn |
| Verdict is not `no_need` but nothing changes (no money moved, no settings or dimension action) | strict | one repair turn |
| A guardrail-failing line gets neither a budget cut nor a settings change | strict | one repair turn |
| A line's reason opens with a signed amount whose sign is opposite to that line's own change (D-097) | strict | one repair turn |
| After reconcile, each reason's opening signed amount is set to the line's final change; a wrong sign also drops the model's opening "to / from" clause (`align_reason`, D-097) | always | warning when the sign was wrong |
| After repair: sums off → **intent-preserving reconcile** (a shortfall goes to the lines the model increased, an excess comes out of its increases; cuts stay) | lenient | warning |
| Line change beyond `MAX_STEP_SIZE_PCT` (20%), line paused (0), verdict differs from the code signal, `no_need` with money moved, uncited or unknown memory, no playbook citation, reasoning outside 5..10 lines | — | warning (shown before approval) |
| New allocations = remaining budget; IO = sum of its lines; plan total = total budget; no negative line | blocking | version saved invalid, run `needs_review` `BUDGET_EXCEEDED` |

## 8. Plan document (`schema_version` `optimization.v1`) and four layers

Saved per version as `plan_v{n}.json` (object store) with `plan_versions` (sha256, valid, validation) and four `reasoning_traces` rows. Keys: `plan_meta`, `campaign`, `budget` (total, spent_to_date, remaining, allocated = spent + new remaining, unallocated, within_budget), `analysis_to_date`, `dimension_pivots`, `dimension_highlights`, `analysis_summary`, `verdict` (level, label, headline, code_signal, agrees_with_code), `reasoning`, `proposal` (remaining_budget, days_remaining, insertion_orders → line_items with original budget, spend, baseline remaining, new remaining, new flight budget, change %, share of remaining, settings changes, reason; stage_split; dimension_actions; reconcile method), `memory_used`, `playbook`, `guardrails`, `projections`, `planner_inputs` (chat versions), `layers`, `validation`. Field dictionary: `doc/data/data_dictionary_v1.md`.

| Layer | Content (always stored, never fewer than four) |
|---|---|
| Observed | Dataset (folder, manifest sha256, input id, KPI table id, data date range); every source file with role, sha256, rows and dataframe id; brief IOs, lines, targets and guardrails; delivery to date per line; memory row ids; playbook file |
| Analysed | Campaign pacing and run rates; per line pacing, KPI index to date and trailing, KPI status; stages; guardrails; dimension highlights; code signal |
| Proposed | Headline, verdict, highlights, new allocation per IO, dimension actions, the constraints respected (total unchanged, spend fixed, allocations add to remaining, human approval) |
| Justified | Reasoning lines, playbook and memory references, labelled assumptions, confidence, risks, what would change the answer |

Observed performance and projections are kept apart: projections live only in `projections` and the UI shows them in a separate, labelled box.

## 9. Configuration (environment variables, `optimization_svc/src/optimization_svc/config.py`)

| Variable | Default | Meaning |
|---|---|---|
| `CAMPAIGN_FOLDERS_ROOT` | (platform) | Folder that holds the campaign folders |
| `OPTIMIZATION_DIMENSION_FILES` | `creative=*Creative*.csv,device=*Device*.csv,geography=*Geography*.csv` | Dimension → file glob (add `age_gender=...` later without code changes) |
| `OPTIMIZATION_DIMENSION_COLUMNS` | `creative=Creative\|Creative Size\|Creative Type,device=Device Type\|Environment,geography=Country\|Region` | Group-by columns per dimension |
| `OPTIMIZATION_LINE_ITEM_SOURCE` | `creative` | Dimension file used for line pacing and KPIs |
| `OPTIMIZATION_SDF_IO_FILE`, `OPTIMIZATION_SDF_LI_FILE` | `*SDF-InsertionOrders*.csv`, `*SDF-LineItems*.csv` | SDF globs |
| `OPTIMIZATION_PIVOT_KPIS_FILE` | `optimization_svc/config/pivot_kpis_v1.json` | KPI definitions and brief KPI aliases |
| `OPTIMIZATION_TRAILING_DAYS` | `3` | Trailing window (brief performance rule) |
| `OPTIMIZATION_STAGE_KEYWORDS` | see config.py | Funnel stage keywords per stage |
| `OPTIMIZATION_PLAYBOOK_FILE`, `OPTIMIZATION_PLAYBOOK_MAX_CHARS` | playbook `.pptx`, `60000` | Playbook and prompt cap |
| `OPTIMIZATION_MEMORY_SEED_FILE`, `OPTIMIZATION_MEMORY_MAX_ROWS` | `optimization_svc/data/optimization_memory_seed_v1.csv`, `8` | Memory seed and rows per prompt |
| `OPTIMIZATION_RESCALE_WARN_PCT` | `1` | Allowed allocation gap before repair or reconcile warning |
| `OPTIMIZATION_SEVERE_KPI_INDEX`, `OPTIMIZATION_SEVERE_PACING_POINTS` | `0.85`, `15` | Code signal thresholds |
| `OPTIMIZATION_REASONING_MIN_LINES`, `OPTIMIZATION_REASONING_MAX_LINES` | `5`, `10` | Reasoning length |
| Shared: `PACING_BAND_LOW_PCT`, `PACING_BAND_HIGH_PCT`, `KPI_GOOD_INDEX`, `MAX_STEP_SIZE_PCT`, `LLM_*`, `OPENROUTER_*` | 90, 110, 0.95, 20 | Platform settings (`06_config_env_vars.md`) |

## 10. Review chat, approval and the optimized strategy file

- **Chat** (`POST /runs/{run_id}/chat`, prompt `optimization_chat.md`): the answer has `reply`, four `layers`, `regenerate_plan`, `plan`. Explanations keep the version. A change regenerates: blocks the model left out are carried over from the current version, lines it left out keep their current amount, the planner's message becomes the first reasoning line, the body goes through the same strict check (one repair) and assembly, and is saved as version n+1 (`parent_version`, `change_request`, `planner_inputs`).
- **Approval** (`POST /runs/{run_id}/approval/preview`, then `/approval` with `decision: "approve"` and the latest valid version): writes `approvals` (plan sha256), builds the Excel, then `on_approved` adds one `optimization_memory` row (with the planner chat messages and the approval comment), links it (`added_memory`) and audits it (`memory_row_added`). A failure in that step never undoes the approval; it is logged and audited (`post_approval_failed`).
- **Optimized strategy file** (`GET /runs/{run_id}/export`): sheets `IO Summary`, `Insertion Orders`, `Line Items`, `Guardrails` in the media brief layout with the approved full-flight budgets (spend to date + new remaining), so the file is the brief of the next cycle (tested: `parse_brief` reads it back, totals 235,300); then `Analysis To Date`, `Dimension KPIs`, `Verdict & Reasoning` (with memory used and planner inputs), `Four Layers`, `Sources & Warnings`, `Approval`.

## 11. UI (frontend_svc, Optimization tab)

Left 70%: folder selection and run, stage strip, then **Proposed changes** (D-096: "Needs increase" in red and "Can decrease" in blue, top `VITE_OPT_TOP_CHANGES` line items each, default 4, every row with remaining now → proposed and its justification), then the output in numbered blocks (`components/OptimizationOutput.jsx`): 1 Analysis to date (stat tiles, narrative, working / not working, expandable IO, stage and line tables), 2 Verdict banner (colour by level, code-signal agreement), 3 Reasoning (numbered lines, playbook, memory, assumptions, risks), 4 New assignment matrix (per IO: line items old vs new, settings changes, reason; funnel split; dimension actions), 5 Pivot KPIs by dimension (tabs), 6 Historical memory used (cited rows marked); then budget bar, guardrails, projections (separate box) and the four layers. Right 30%: review and approval chat; **Approve** opens the preview pop-up; after approval **Download** appears.

## 12. Verified (2026-12-11)

- 91 automated tests pass (`pytest`), including `optimization_svc/tests/test_pivots_and_analysis.py`, `test_proposal_and_memory.py`, `test_optimization_api.py` (select → run → plan → chat v2 → approval → memory row → export parsed as a brief → trace and audit → environment isolation) and `tests/test_v1_e2e.py`.
- A live run with OpenRouter `openai/gpt-4o-mini` on DS01 simplified completed in about 20 s: verdict `very_necessary` (agrees with code), playbook slide and memory row cited, chat change produced v2, approval added a memory row, the Excel exported.

## 13. Not in v1 (V2 candidates)

Cross-dimension pivots (geo × device, age × gender); age/gender, exchange, video, reach, Floodlight, verification (IVT, brand safety) and change-history files; new line items; search and social optimization; outcome back-fill into memory rows (`outcome` column); semantic memory retrieval; charts (see the parked V2 design `doc/architecture/17_v2_parked_optimization_insights_and_three_options.md`).
