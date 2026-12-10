# 17 — Optimization VERSION 2 (PARKED): insight charts, chat dock and three options

> **VERSION 2 — PARKED. DESIGN ONLY. DO NOT IMPLEMENT.**
> Written 2026-12-11 (IST) on owner instruction I-57. No code, migration, prompt, config or UI change follows from this page until the product owner reopens Version 2 in chat and approves this page (Gate A for V2). Version 1 (optimization run flow, `optimization.v1` output, 70/30 layout of D-057) is **unchanged** by this page. Everything here is labelled **[Planned V2]**.

Flow: `doc/flowDetails/v2_parked_optimization_insights_flow.md` and `.drawio`. Decisions D-066 to D-073 (all `Proposed`). Questions Q-068 to Q-077.

---

## 1. What Version 2 adds

| # | Item | Owner's words (I-57) | Section |
|---|---|---|---|
| V2-A | **Insight charts** shown as soon as the KPIs and insights are analysed: KPI planned, KPI achieved, current pace, current performance and more | "show some graphs … when we have the KPI insights" | 3, 4 |
| V2-B | **Chat dock**: the chat leaves the fixed right 30%. It becomes an openable chat at the bottom right. Open: it pushes the work area to the left 70%. Minimised: the charts use the full width | "openable chat … can be minimized so that the human analyzes the graph" | 5 |
| V2-C | **Three options** instead of one: the model proposes three distinct optimizations; the planner compares, refines and approves one | "it should give 3 strategies or optimizations instead of 1" | 6 |
| V2-D | Other Version 2 items already found in the whiteboard photos and our docs, gathered in one place | "from the images or any other documentation" | 10 |

V2-A, V2-B and V2-C are the **core of Version 2**. V2-D is the Version 2 backlog, ranked for the owner to choose from.

## 2. Principles that do not change

1. Code computes every number. Charts draw stored numbers; they never compute. The model never recomputes a chart value.
2. Observed, analysed and projected values are drawn apart: projected values are dashed and labelled "Projected", never on the same solid line as observed data.
3. Four layers for every AI output (section 6.4).
4. AI never writes to a live media platform. Approval is recorded in `approvals`.
5. Each option stays inside the remaining budget and the guardrails (G-10 step size, G-11 tracking first).
6. Thresholds, counts and defaults are configuration (section 9). Nothing is hard-coded.
7. The V2 database is `media_engine_v2` (D-049). V1 stays running on `media_engine_v1`.

## 3. When the charts appear (the insight checkpoint)

The run already has a point where code has finished the analysis and the model has not yet been called (stage `analysing`, V1). Version 2 names this point the **insight checkpoint**.

1. Stage `analysing` ends. Code writes the analysis to date (campaign, insertion orders, funnel stages, line items, KPI rows) as today.
2. New stage `building_insights` **[Planned V2]**: code turns the analysis into one chart payload (section 4) and stores it as an insight snapshot.
3. The UI sees `insights_ready = true` on the run poll and draws the **Insights** section at once, while the stage strip moves on to `calling_llm`.
4. The planner can read the charts during the model call (typically 30 to 180 s). The three options arrive later, below the charts.
5. If `building_insights` fails, the run does **not** fail: the charts show "Insights not available (`INSIGHTS_FAILED`)" and the run continues to the model. Charts are a view, not a gate.

## 4. Chart catalogue

All charts read `GET /api/optimization/v2/runs/{run_id}/insights` (section 7). Each chart carries a layer badge and the as-of date.

| ID | Chart | Question it answers | Marks | Data (fields of the insight payload) | Layer |
|---|---|---|---|---|---|
| CH-01 | **KPI scorecard** (one tile per campaign KPI, primary first) | What was planned, what was achieved, are we on target? | Tile: planned target, achieved to date, achieved over trailing days, KPI index, status chip, direction arrow | `scorecard[]`: `kpi_key`, `label`, `direction`, `target`, `actual_to_date`, `actual_trailing`, `index_to_date`, `index_trailing`, `status` | Observed (actual), Analysed (index) |
| CH-02 | **Budget burn** | How much have we spent against plan, and where will we land? | Line: cumulative actual spend (solid); even-pace planned line (thin grey); projected spend to flight end at trailing rate (dashed); "today" marker; budget cap line | `burn.daily[]` (`date`, `spend_cum`, `planned_cum`), `burn.projection[]`, `burn.budget_total`, `burn.as_of` | Observed + Projected (separate series) |
| CH-03 | **Pace by level** | Which insertion orders, funnel stages and line items are under or over pace? | Horizontal bullet bars, pacing % with the 90–110% band shaded; level switch: insertion order, stage, line item | `pacing[]`: `level`, `id`, `name`, `budget`, `spend_to_date`, `expected_to_date`, `pacing_pct`, `status` | Analysed |
| CH-04 | **KPI planned vs achieved by line item** | Which lines beat or miss their KPI target? | Bullet chart per line: target marker, actual bar, trailing tick; colour by status; lower-is-better KPIs drawn so "better" is always to the right (index scale) | `kpi_by_line[]`: `line_item_id`, `kpi_key`, `target`, `actual_to_date`, `actual_trailing`, `index_to_date`, `index_trailing` | Observed + Analysed |
| CH-05 | **Daily KPI trend** | Is performance improving or getting worse? | Line of the daily KPI value with the target as a reference line; trailing window shaded; line-item selector | `trend[]`: `line_item_id`, `date`, `kpi_value`; `target` | Observed |
| CH-06 | **Quadrant map** (pace × performance) | Where does each line sit: protect, fix efficiency, unlock delivery, rebuild? | Scatter: x = pacing %, y = KPI index, dot size = spend, quadrant lines at the 90–110% band and index 0.95; tracking-break lines listed apart (not plotted) | `quadrant[]`: `line_item_id`, `pacing_pct`, `kpi_index`, `spend`, `quadrant` | Analysed |
| CH-07 | **Quadrant movement over time** | How did each line move? (whiteboard: "show the movement of a point", "time evolution of this chart") | Same scatter with a short trail per dot: positions at each checkpoint day (for example day 3, 6, 9 …), arrow at the latest | `quadrant_history[]`: `line_item_id`, `as_of_date`, `pacing_pct`, `kpi_index` | Analysed |
| CH-08 | **Split planned vs actual** | Is money flowing where the plan said (by funnel stage and channel)? | Paired bars per stage or channel: planned share (from brief) and actual share to date | `split[]`: `dimension`, `value`, `planned_share`, `actual_share`, `planned_amount`, `actual_amount` | Observed |
| CH-09 | **Breakdown winners and losers** | Which device, geography, creative, environment or exchange drives or drags the KPI? | Diverging bars of KPI index by group, top 5 and bottom 5 per dimension, minimum volume applied | `breakdowns[]`: `dimension`, `group`, `kpi_key`, `value`, `index`, `denominator` | Observed + Analysed |
| CH-10 | **Guardrail strip** | Are viewability, invalid traffic, frequency and brand safety within limits? | One chip per guardrail: pass, fail, not evaluated | `guardrails[]`: `guardrail_id`, `status`, `value`, `limit` | Analysed |
| CH-11 | **Option comparison** (after the model) | How do the three options differ from today and from each other? | Grouped bars per option: budget moved, lines changed, projected end pacing %, projected KPI; dashed (projected) | `options[]` from the plan (section 6) | Projected |

Chart rules.

- Order on screen: CH-01 scorecard, CH-02 burn, CH-03 pace, CH-04 KPI vs target, CH-06/07 quadrant, CH-08 split, CH-09 breakdowns, CH-10 guardrails, CH-05 trend (on demand). CH-11 sits above the options cards.
- A value that code could not compute (`not_evaluated`, `zero_denominator`, missing column) is shown as an empty slot with the reason, never as zero.
- Currency and dates use the campaign currency and the planner's locale.
- Every chart has an "Ask about this" icon. It opens the chat dock with the chart id and the visible filter attached as context (section 5.3).
- Every chart has a data table toggle (accessible view, same numbers).
- Colours come from the existing theme variables (D-057). Status colours: on target, watch, off target, not evaluated; each also has an icon so colour is never the only signal.
- Chart library is a build choice for the V2 build (Q-070). The payload is library-neutral.

## 5. Chat dock (replaces the fixed 30% chat column in Version 2)

### 5.1 States

| State | What the planner sees | Work area width |
|---|---|---|
| `minimised` (default after a run starts, Q-071) | Round launcher at the bottom right, label "Review and approval". Badge shows unread replies, or "3 options ready" when the plan arrives | 100% |
| `open` | Docked panel on the right, full height under the top bar. The work area is **pushed** (not covered) to the left 70%. Panel header: title, minimise button | 70% work, 30% chat |

Narrow screens (below the existing breakpoint): `open` is a full-width bottom sheet over the work area, because a 70/30 push is not readable.

### 5.2 Wireframes

```
Minimised                                          Open
+------------------------------------------------+ +------------------------------+-----------------+
| Top bar                                        | | Top bar                      |                 |
+------------------------------------------------+ +------------------------------+ Review and      |
| Input · stages                                 | | Input · stages               | approval   [_]  |
+------------------------------------------------+ +------------------------------+                 |
| INSIGHTS (charts, full width)                  | | INSIGHTS (charts reflow to   | chat thread     |
|  CH-01 scorecard tiles                         | |  70% width)                  | (four-layer     |
|  CH-02 burn        CH-03 pace                  | |                              |  tabs per reply)|
|  CH-04 KPI vs target   CH-06 quadrant          | |                              |                 |
+------------------------------------------------+ +------------------------------+ context chip:   |
| OPTIONS A · B · C  (+ CH-11 comparison)        | | OPTIONS A · B · C            | "CH-03 pace"    |
+------------------------------------------------+ +------------------------------+                 |
| Approval bar: selected option · [Approve]      | | Approval bar                 | [message][Send] |
|                                         ( O )  | |                              |                 |
+------------------------------------------------+ +------------------------------+-----------------+
                                launcher ^
```

### 5.3 Behaviour

1. Open: click the launcher, press the keyboard shortcut (Q-071), or click "Ask about this" on a chart or an option card. The last two attach a **context chip** (chart id or option id) that is sent with the next message.
2. Minimise: the header button or `Esc`. The thread, draft text and context chip are kept.
3. The state is kept per browser tab for the run (session storage); a new run starts `minimised`.
4. When the width changes, charts redraw to the new width (resize observer). No chart is cut off or scrolled sideways.
5. The panel animates for at most 200 ms, and not at all when the browser asks for reduced motion.
6. The **Approve** button moves out of the chat header into a fixed **approval bar** at the bottom of the work area, so approval does not depend on the chat being open. The approval modal is unchanged except that it names the selected option.
7. While a run is `queued` or `running`, the launcher works and the thread is readable, but sending is disabled (as V1, `409 STATE_CONFLICT`).
8. Focus moves into the panel on open and back to the launcher on minimise. The launcher has an accessible name and an unread count announced to screen readers.

## 6. Three options (`optimization.v2` output)

### 6.1 What the model returns

One model call returns exactly **three options** (count from `OPT_V2_OPTION_COUNT`, default 3). Each option follows an **archetype** so the three are truly different. Archetypes are configuration (`OPT_V2_OPTION_ARCHETYPES`); the proposed defaults are:

| Key | Archetype | Intent | Typical moves |
|---|---|---|---|
| A | **Re-pace and protect** (conservative) | Fix pace, keep what works, least disruption | Re-spread remaining budget to land on budget; no new lines; settings fixes (frequency, bids) |
| B | **Rebalance to winners** (balanced) | Move money from Q4/Q2 lines to Q1/Q3 lines within the step size | Budget moves up to the step size; pause the worst breakdown groups |
| C | **Restructure for the KPI** (bold) | Maximise the primary KPI for the rest of the flight | Largest allowed moves, new `PROP-` line items, stage split change; flagged higher risk |

Model output per option (code adds the numbers):

- `option_key` (A, B, C), `archetype`, `title` (≤ 8 words), `summary_lines` (3 to 5).
- `proposal`: new remaining budget per line item, settings changes, breakdown actions (same shape as the V1 proposal, one per option).
- `justification`: 5 to 10 lines citing KPI row ids, playbook slides and memory ids; assumptions labelled; `risks[]`; `what_would_change_this[]`; `confidence` (low, medium, high).

Shared by all three: `analysis_summary` and `verdict` (as V1). Plus one `recommended_option_key` with a two-line reason.

### 6.2 What code adds to each option

Code, never the model, computes per option: new line and insertion-order budgets (D-059 rule), total moved, number of lines changed, projected end pacing %, projected KPI for the rest of the flight (method `OPT_V2_PROJECTION_METHOD`, default "trailing rate × new budget", labelled as an assumption), and the check results.

### 6.3 Checks per option

Each option is checked on its own with the V1 rules (`BUDGET_EXCEEDED`, `STEP_SIZE_EXCEEDED`, `TRACKING_FIRST`, `GROUNDING_FAILED`, totals). Then the set is checked:

| Gate | Yes | No |
|---|---|---|
| Model returned `OPT_V2_OPTION_COUNT` options? | Continue | One repair retry asking for the missing options; still short → `OPTIONS_INCOMPLETE` warning, show what came |
| Each option passes its checks? | Option `valid` | Option shown greyed with its error codes; it cannot be selected |
| At least one option valid? | Run `succeeded` | Run `needs_review` with `NO_VALID_OPTION` |
| Options distinct? (budget moved between any two options differs by ≥ `OPT_V2_MIN_OPTION_DISTANCE_PCT` of remaining budget, or a different action set) | Continue | Warning `OPTIONS_NOT_DISTINCT` on the pair (not blocking) |
| `recommended_option_key` points to a valid option? | Badge "AI recommends" on it | No badge; warning |

### 6.4 Four layers with three options

| Layer | Stored once or per option | Content |
|---|---|---|
| Observed | Once per plan version | Dataset files and hashes, row counts, dates, the insight snapshot id |
| Analysed | Once per plan version | Pacing, KPI index, quadrants, breakdowns (the chart payload) |
| Proposed | **Per option** | The option's moves and the code-computed budgets and projections |
| Justified | **Per option**, plus one for the recommendation | Reasoning, labelled assumptions, confidence, risks, what would change it |

Projected values stay on the proposed layer and in dashed chart marks, apart from observed values.

### 6.5 Options in the UI

- Three cards side by side (stacked on narrow screens), each: key and archetype, title, budget moved, lines changed, projected end pacing, projected KPI, confidence, risk chip, "AI recommends" badge, validity, [Select], [Ask about this], [Details].
- **Details** opens the option's line items and insertion orders table and its four layers.
- **Select** marks one option for approval; the approval bar shows "Option B selected · plan v2".
- CH-11 above the cards compares the three with "today" as the baseline.

### 6.6 Chat with three options

The chat request carries an optional `option_key` (from the context chip or the selected option). The model can:

1. Answer without change (`regenerate_plan = false`).
2. Refine **one** option (`regenerate_scope = "option"`): a new plan version where only that option changes; the others are copied.
3. Regenerate **all three** (`regenerate_scope = "all"`), for example after the planner adds context ("client wants no new line items").

Every regenerated version is checked as in 6.3.

### 6.7 Approval and export

- Approval names exactly one valid option of the latest valid plan version: `{plan_version, option_key, decision: "approve"}`.
- The export workbook holds the approved option as in V1 (insertion orders and line items first), plus two new sheets: `Insights` (the chart tables at the checkpoint) and `Options considered` (all three, with check results and the reason the planner chose one, if given).
- The planner may type a short "why this option" note in the approval modal (optional, Q-074). It is stored on the approval and feeds the memory (section 10, B-02).

## 7. API **[Planned V2]**

Version 2 routes use the `/v2` path, so V1 clients keep working. Error envelope as in `doc/api/09_api_contract.md`.

| Method and path | Purpose | Request | Response (main fields) | Errors |
|---|---|---|---|---|
| `GET /api/optimization/v2/runs/{run_id}` | Run poll | — | V1 fields plus `insights_ready`, `options_ready` | `404 NOT_FOUND` |
| `GET /api/optimization/v2/runs/{run_id}/insights` | Chart payload at the checkpoint | `?checkpoint=latest` | `{insight_snapshot_id, as_of, currency, scorecard[], burn{}, pacing[], kpi_by_line[], trend[], quadrant[], quadrant_history[], split[], breakdowns[], guardrails[]}` | `404 NOT_FOUND`, `409 INSIGHTS_NOT_READY`, `500 INSIGHTS_FAILED` |
| `GET /api/optimization/v2/runs/{run_id}/plan` | Plan with three options | `?version=n` | `{plan_version, analysis_summary, verdict, recommended_option_key, options[{option_key, archetype, title, valid, check_codes[], budget_moved, lines_changed, projected{}, layers{proposed, justified}, insertion_orders[]}], layers{observed, analysed}}` | `404`, `409 STATE_CONFLICT` |
| `POST /api/optimization/v2/runs/{run_id}/chat` | Chat turn | `{message, option_key?, chart_context?{chart_id, filter}}` | `{reply, layers, plan_changed, plan_version, regenerate_scope}` | `409 STATE_CONFLICT`, `404 OPTION_NOT_FOUND`, `LLM_*` |
| `POST /api/optimization/v2/runs/{run_id}/approval/preview` | Modal content | `{option_key}` | `{plan_version, option_key, highlights[], budget{}, actions_count, warnings[]}` | `404 OPTION_NOT_FOUND`, `422 OPTION_INVALID` |
| `POST /api/optimization/v2/runs/{run_id}/approval` | Approve one option | `{plan_version, option_key, decision: "approve", note?}` | `{approval_id, export_ready}` | `409 STALE_PLAN_VERSION`, `409 STATE_CONFLICT`, `422 OPTION_INVALID` |
| `GET /api/optimization/v2/runs/{run_id}/export` | Workbook | — | `.xlsx` | `409 APPROVAL_REQUIRED` |

Example insight payload (trimmed):

```json
{
  "insight_snapshot_id": "ins-7f2c",
  "run_id": "run-91ab",
  "as_of": "2026-03-15",
  "currency": "USD",
  "scorecard": [
    {"kpi_key": "cpcv", "label": "CPCV", "direction": "lower", "target": 0.04,
     "actual_to_date": 0.046, "actual_trailing": 0.043, "index_to_date": 0.87,
     "index_trailing": 0.93, "status": "watch"}
  ],
  "burn": {"budget_total": 250000, "as_of": "2026-03-15",
           "daily": [{"date": "2026-03-01", "spend_cum": 8100, "planned_cum": 8333}],
           "projection": [{"date": "2026-03-30", "spend_cum": 241000, "method": "trailing_rate"}]},
  "pacing": [{"level": "insertion_order", "id": "IO-002", "name": "Awareness_CTV",
              "budget": 90000, "spend_to_date": 31000, "expected_to_date": 45000,
              "pacing_pct": 68.9, "status": "under"}]
}
```

## 8. Data and persistence **[Planned V2]** (database `media_engine_v2`, schema `optimization` unless stated)

| Table | Owner | Key | Columns (main) | Written by | Read by |
|---|---|---|---|---|---|
| `optimization_insight_snapshots` | optimization | `insight_snapshot_id` (PK) | `run_id` (FK `runs`), `environment_id` (FK), `as_of_date`, `checkpoint_label`, `payload_uri` (object store JSON), `chart_count`, `status` (`ready`, `failed`), `error_code`, `created_at` | stage `building_insights` | `GET .../insights`, export |
| `optimization_quadrant_history` | optimization | (`run_id`, `line_item_id`, `as_of_date`) | `pacing_pct`, `kpi_index`, `spend_to_date`, `quadrant` | stage `building_insights` (one row per line per checkpoint day, rebuilt from the daily data) | CH-07 |
| `optimization_options` | optimization | `option_id` (PK) | `plan_version_id` (FK `plan_versions`), `option_key` (A, B, C), `archetype`, `title`, `valid`, `check_codes_json`, `budget_moved`, `lines_changed`, `projected_json`, `recommended` (bool), `created_at`. Unique (`plan_version_id`, `option_key`) | stage `validating`, chat regenerate | plan, preview, approval, export |
| `approvals` (platform, existing) | platform | `approval_id` | **new** `option_id` (FK `optimization_options`, null for strategy), **new** `note` | approval | export, audit |
| `reasoning_traces` (platform, existing) | platform | — | **new** `option_id` (nullable): proposed and justified rows per option | validating, chat | four-layer view |
| `trace_links` (platform, existing) | platform | `link_id` | new relations: `charted_from` (insight snapshot → KPI table), `option_of` (option → plan version), `selected_option` (approval → option), `asked_about` (chat message → chart or option) | as named | trace queries |

Object store: `output/<env>/optimization/<run_id>/insights/<insight_snapshot_id>.json`.

Migrations: `optimization_svc/migrations/0004_optimization_v2_insights_options.sql` and a platform migration for the two new columns, both with the `_v2` rule of D-049. Not written now.

## 9. Configuration **[Planned V2]** (to add to `06_config_env_vars.md` when V2 is reopened)

| Variable | Default | Meaning |
|---|---|---|
| `FEATURE_OPTIMIZATION_V2` | `false` | Master switch. `false` keeps the V1 screen and contract |
| `OPT_V2_OPTION_COUNT` | `3` | Number of options the model must return |
| `OPT_V2_OPTION_ARCHETYPES` | `repace_protect,rebalance_winners,restructure_kpi` | Archetype per option key, in order |
| `OPT_V2_MIN_OPTION_DISTANCE_PCT` | `5` | Distinctness threshold, % of remaining budget |
| `OPT_V2_PROJECTION_METHOD` | `trailing_rate` | Projection method for CH-02 and option projections |
| `OPT_V2_QUADRANT_CHECKPOINT_DAYS` | `3` | Spacing of quadrant history points (CH-07) |
| `OPT_V2_BREAKDOWN_TOP_N` | `5` | Groups per side in CH-09 |
| `OPT_V2_BREAKDOWN_MIN_VOLUME` | `1000` | Minimum denominator (impressions or equivalent) for a CH-09 group |
| `OPT_V2_CHAT_DOCK_DEFAULT` | `minimised` | Dock state when a run starts |
| `OPT_V2_LLM_MAX_OUTPUT_TOKENS` | `16000` | Three options need about three times the V1 output |
| `OPT_V2_LLM_TIMEOUT_S` | `180` | Model timeout for the three-option call |

The LLM route is unchanged: adapter from `LLM_PROVIDER` (OpenRouter today, D-058).

## 10. Other Version 2 items found in the photos and docs (backlog)

Ranked by value to the planner. B-01 to B-04 sit closest to the core and are recommended for the same V2 release; the rest are later.

| ID | Item | Source | Why | Rank |
|---|---|---|---|---|
| B-01 | **Time-evolution quadrant** (dots move over time) | Photo `quadrant_chart_and_ai_tool_review.jpg`; `01_...` (V2 time evolution); S-02 | Shows trend, not a snapshot | Core (CH-07) |
| B-02 | **Historical memory write-back**: approved option, its reasoning, the planner note and later outcome become memory rows fed back to the model | Photo `flow2_optimization_strategy_and_memory.jpg` (approved plan → LLM → hist memory → LLM); `sme_playbook_v1_v2_roadmap.jpg` item 5; S-07 | Closes the learning loop; V1 reads a seeded memory only | Core |
| B-03 | **Scenario simulator** ("what if X% moves from A to B") as a fourth, planner-built option, checked and projected by code | S-01; end-to-end photo ("forecast and scenarios") | Planners ask this first | Core |
| B-04 | **Outcome tracking**: after approval, the next run compares what the option projected with what happened (projected vs actual chart) | End-to-end photo ("audit trail → learn"); `applied_manually` record in V1 flow deferred list | Calibrates confidence (S-14) and feeds B-02 | Core |
| B-05 | Optimization plan in **ad-platform upload format** (DV360 structured data file for insertion orders and line items), downloaded for a human to upload | Photo Flow 2 ("optimization plan to adv platform IO & LI") | Saves re-typing; AI still never writes to the platform (D-004) | Next |
| B-06 | **Pushback and re-run** with `parent_run_id`; per-action approval with the approval matrix; applied-manually record | V1 flow, deferred table | Governance depth | Next |
| B-07 | **Volume floor, learning-phase and final-days freeze** (G-09, G-12, G-13) applied to options | V1 flow, deferred table | Avoids moves on thin or locked data | Next |
| B-08 | **Alerts**: daily pacing and tracking health, pushed to the planner | S-12 | Playbook daily cadence | Later |
| B-09 | **Browser folder upload** and multi-file select; then platform connectors (DV360, CM360, Google Ads, Meta) | V1 limits; Q-054; S-10 | Removes the server-folder step | Later |
| B-10 | **Masked chatbot with historical learning** (campaign details masked) | Photo `sme_playbook_v1_v2_roadmap.jpg` item 4; S-08 | Q&A across campaigns without exposing client detail | Later |
| B-11 | **Five test cases per scenario** and the 15-scenario rating set extended to three options (rate each option) | Same photo, items 2 and 6; `15_...` | Measures option quality, not only one answer | Later |
| B-12 | **Consultancy in step 1 (closed loop)**: the model asks clarifying questions before proposing | Same photo, item 3; S-09 | Better context before options | Later |
| B-13 | **Domain guardrail list and existing-AI-tool review** shown with the options | Photo `quadrant_chart_and_ai_tool_review.jpg` | Explains why an option is blocked | Later |
| B-14 | **One-page export** (PDF or Dentsu-template PPTX) of charts and the approved option; **client-facing masked view** | S-04, S-05 | Challenge deliverable; client-safe output | Later |
| B-15 | **Channel and market trees** (Search, Social, Programmatic; US, UK) as chart filters once data from more platforms arrives | Photo `channel_mix_trees_and_markets.jpg` | Multi-platform view | Later |

## 11. What Version 2 does not change

- The V1 pipeline stages before `building_insights`, the analysis rules, the KPI index and quadrant definitions (`03_glossary.md` section 3).
- The LLM adapter, failover and PII rules.
- The strategy tab. (The chat dock could later be reused there; that is a separate owner decision, Q-076.)
- No write-back to ad platforms (D-004).

## 12. Acceptance (for when Version 2 is built)

1. With `FEATURE_OPTIMIZATION_V2=false` the V1 screen and contract are unchanged (regression tests pass).
2. On a DS01 run, the Insights section shows CH-01 to CH-04 and CH-06 before the model stage ends.
3. Every chart number equals the stored analysis value (test compares payload to analysis).
4. Projected marks are dashed and labelled; no projected value sits on an observed series.
5. Dock: minimised gives 100% work width; open gives a 70/30 push; `Esc` minimises; thread and draft survive minimise.
6. The plan shows three options; each has its own checks; an invalid option cannot be selected; at least one valid option or the run is `needs_review` with `NO_VALID_OPTION`.
7. Approval stores `option_id`; the export has the approved option, `Insights` and `Options considered` sheets.
8. Each option has proposed and justified layers; observed and analysed are shared and present.
9. Trace query from an approval reaches option → plan version → LLM call → insight snapshot → KPI table → data frames.

## 13. Open questions

Q-068 to Q-077 in `doc/questions/domain_expert_questions.csv`: chart priority, chart library, dock default and shortcut, archetypes, projection method, approval note, distinctness threshold, reuse of the dock on Strategy, and which backlog items join the V2 release.
