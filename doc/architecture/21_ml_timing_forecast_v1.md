# 21 — ML timing forecast in the strategy service (v1)

Status: **Built 2026-12-11 on owner instruction I-67** ("go ahead with the coding"); design and decisions D-102 to D-106 are **Proposed** until the product owner reviews this document. Flow: `doc/flowDetails/ml_timing_forecast_flow.md` and `.drawio`. Code: `strategy_svc/src/strategy_svc/ml/`. Tests: `strategy_svc/tests/test_ml_timing.py`, plus two end-to-end tests in `test_strategy_api.py`.

## 1. Why, and where it sits

Until now the strategy pipeline was rules (code checks, budget maths) plus one LLM. This adds a **machine-learning layer**, so a run now uses four kinds of computation:

| Kind | What it does in a strategy run | Where |
|---|---|---|
| Rule-based | Brief profile by label, budget maths, matrix to 100%, checks, guardrails | `ingest/profile.py`, `services/plan.py` |
| Retrieval | Historical memory by domain, whole playbook | `services/memory.py`, `services/context.py` |
| **ML / DL (new)** | **Forecast the KPI index by start date and segment; recommend a start date and the strongest days, dayparts, devices, gender, age bands, geographies, creatives and audiences** | `ml/` |
| LLM | Reads brief, playbook, memory **and the ML forecast**; decides the matrix, line items, brief changes and the timing; writes the reasoning | `services/pipeline.py`, `prompts/strategy_plan.md` |

This is a multi-agent shape with a **fixed order** in v1: the ML agent always runs, its output is evidence for the LLM agent. The LLM does not yet choose to call it (section 6).

## 2. Model choice (top 3)

The data is **tabular** (about 20 mixed categorical and numeric columns, about 1,000 rows), the target is one number, and the forecast must run in seconds on a CPU inside the existing container. That rules out heavy sequence models for v1 and favours tree ensembles plus one small neural network.

| # | Model | Family | Why it is in the top 3 | Holdout R² (MAE) on v1 data | Train / score |
|---|---|---|---|---|---|
| 1 | **LightGBM** | Gradient-boosted trees | Best accuracy on small tabular data; handles categories and interactions; fast; the industry default for this shape | **0.588** (0.100) | ~1 s / ms |
| 2 | **Random forest** | Bagged trees | Robust with little tuning, hard to overfit; the spread between trees is a free uncertainty signal; a different error pattern from boosting, so it steadies the ensemble | 0.446 | ~0.7 s / ms |
| 3 | **Neural network (MLP 64-32)** | Deep learning (feed-forward) | The deep-learning member; learns smooth interactions (season × device × daypart) that trees cut into steps; the same network grows into the entity-embedding model in section 10 | 0.547 | ~2 s / ms |
| — | **Ensemble (mean of 3)** | — | What the pipeline uses; the three models' agreement is part of the confidence | **0.586** (0.1005) | — |
| — | Baseline: predict the mean | — | Reference | MAE 0.1635 | — |

Considered and not chosen for v1: XGBoost and CatBoost (same family as LightGBM, no gain at this size), Prophet and SARIMA (need one long series per segment; we have many short campaigns), TabNet and FT-Transformer (need far more rows to beat boosting), Temporal Fusion Transformer and N-HiTS (sequence models for daily delivery; see section 10).

All three learn `log(kpi_index)` because the effects multiply; predictions are turned back with `exp`. If LightGBM is not installed, scikit-learn's `HistGradientBoostingRegressor` (same algorithm) stands in and the model card says so.

## 3. Dataset: `ml_timing_history.v1`

File `strategy_svc/data/ml_timing_history_v1.csv`, written by `strategy_svc/tools/build_ml_timing_history.py --rows 1000 --seed 42` (same seed, same file). **Synthetic and fictional**: no company, brand or person. One row = one delivery slice of a past campaign.

| # | Column | Type | Values | Used as feature |
|---|---|---|---|---|
| 1 | `record_id` | id | `MLH-00001` … | no |
| 2 | `campaign_ref` | id | `SYN-C0001` … (3 to 8 slices per campaign) | no |
| 3 | `domain` | category | 9 domains of the memory table (FMCG, Apparel, …) | yes |
| 4 | `subdomain` | category | 2 to 4 per domain (Snacks, EV, …) | yes |
| 5 | `objective` | category | Awareness, Consideration, Conversion, Lead gen, App installs | yes |
| 6 | `market` | category | US, UK, IN, CA, AU, DE | yes |
| 7 | `channel` | category | search, social, programmatic | yes |
| 8 | `funnel_stage` | category | awareness, consideration, conversion | yes |
| 9 | `start_date` | date | 2023-01-01 to 2025-12-31 | as month, day-of-year (sin, cos), start weekday |
| 10 | `flight_days` | int | 14 to 60 | yes |
| 11 | `day_of_week` | category | Mon … Sun | yes |
| 12 | `daypart` | category | early_morning, morning, afternoon, evening, prime_night, late_night | yes |
| 13 | `device` | category | mobile, desktop, ctv, tablet | yes |
| 14 | `gender` | category | female, male, all (aggregate audience segment, not a person) | yes |
| 15 | `age_band` | category | 18-24 … 55+ | yes |
| 16 | `geo_region` | category | metro_tier1, metro_tier2, suburban, rural, coastal | yes |
| 17 | `creative_format` | category | video_15s, video_30s, display_static, display_rich, carousel, text_ad | yes |
| 18 | `audience_type` | category | prospecting, retargeting, lookalike, contextual | yes |
| 19 | `daily_budget_usd` | number | log-normal, median about 1,300 | yes |
| 20 | `impressions` | int | outcome | **no** (leaks the target) |
| 21 | `clicks` | int | outcome | **no** |
| 22 | `conversions` | int | outcome | **no** |
| 23 | `cpm_usd` | number | outcome | **no** |
| 24 | `kpi_index` | number | **target**; 1.0 = domain baseline, higher is better | target |

How the target is generated (so we can check the models find real structure): a seasonal bump when the start is about **8 days before a domain demand peak** (for example Black Friday for electronics and retail, January for travel and financial services); day-of-week curves by domain group; daypart curves by device; device by channel; creative and audience by funnel stage; geography; fixed gender and age effects per subdomain; a small gain for longer flights; 6% log-normal noise. Source: `strategy_svc/src/strategy_svc/ml/synthetic.py`.

## 4. What the tool computes

Inputs (from the brief, or from the API caller): `domain`, `subdomain`, `objective`, `market`, `flight_start`, `flight_end` or `flight_days`, optional `channels` and `stages`.

1. **Segment grid.** A seeded sample of `ML_SEGMENT_SAMPLES` (48) delivery segments for each of the 9 insertion orders (432 rows).
2. **Start-date curve.** For every start within ±`ML_START_SHIFT_MAX_DAYS` (14) of the brief start (29 dates), each model predicts the grid; the ensemble is the mean.
3. **Best start.** Each day of shift costs `ML_SHIFT_PENALTY_PCT_PER_DAY` (0.1%), so a far date must earn its distance. A shift is proposed only if the raw uplift over the brief date is at least `ML_MIN_UPLIFT_PCT` (2%); otherwise the brief date is kept. The window keeps the answer close to the planned date, as the owner asked.
4. **Segment ranks.** At the recommended start, one dimension at a time (day of week, daypart, device, gender, age band, geography, creative, audience) is set to each value; values are ranked by projected KPI index and shown as % against the dimension average.
5. **Confidence.** `high` if ensemble R² ≥ 0.6, the three models agree on the direction (earlier, keep, later) and the domain is known; `medium` if R² ≥ 0.4 and the domain is known; else `low`. An unknown domain (for example "Pet care") still runs, at `low`.

Example (DS01 brief, FMCG Snacks, start 2026-11-15): keep the date (best found +1.0%, below 2%); LightGBM +1 day, random forest 0, neural network +3 days; best days Sat, Fri; dayparts prime night, evening; devices mobile, desktop. A consumer-electronics brief starting 2026-12-02 is moved **12 days earlier to 2026-11-20 (+3.4%)**, ahead of the late-November peak built into the data, which is the expected answer.

## 5. Pipeline step, parallelism and the latency gate

The owner's rule: keep the ML step only if it adds about 5 to 10 seconds; drop it if it adds 30 to 60.

- The tool starts **right after** `extracting_text`, on a background thread, and runs **in parallel** with the playbook and memory load inside the existing `loading_context` stage. The stage strip is unchanged (I-62); the stage detail line gains "ML timing: …".
- `collect()` waits at most `ML_FORECAST_TIMEOUT_SECONDS` (10) **counted from the start of the step**. Past that, or on any error, the result is `status: unavailable` with the reason, and the run goes on without it. The ML step can never fail a plan.
- Models are trained once per data file and saved with joblib in `ML_TIMING_MODEL_DIR` (key: data file SHA-256, model list, seed, holdout). A run only loads and scores. The service loads (or trains) them in the background at start-up (`main.py` → `warm_up()`).

**Measured on the development laptop (Windows, Python 3.14, CPU), DS01 brief, mock LLM:**

| Measure | ML on | ML off | Added |
|---|---|---|---|
| `loading_context` stage, run 1 (models loaded from disk in the run) | 4.80 s | 0.29 s | 4.5 s |
| `loading_context` stage, runs 2 and 3 (warm) | 3.56 s, 2.72 s | 0.04 s, 0.03 s | 2.7 to 3.5 s |
| Tool call alone, warm (scoring 29 dates + 40 segment values × 3 models) | 2.6 to 2.9 s | — | — |
| Load saved models in a new process | 0.2 s | — | — |
| Train from scratch (first ever, then saved) | 6.7 s | — | not in a run after warm-up |
| Import scikit-learn and LightGBM (once per process, at start-up) | about 7 s | — | not in a run |

**Verdict: within budget** (2.7 to 4.8 s added, against 5 to 10 s allowed, and a real LLM plan takes far longer). Decision D-104. If it ever exceeds the budget, lower `ML_SEGMENT_SAMPLES`, drop the random forest from `ML_TIMING_MODELS`, or set `ML_TIMING_ENABLED=false`.

## 6. The tool contract

The same function is used three ways:

| Use | How | Status |
|---|---|---|
| Fixed pipeline step | `ml.tool.submit()` / `collect()` in `services/pipeline.py` | Implemented (v1) |
| HTTP | `POST /api/strategy/v1/ml/timing-forecast`, `GET /api/strategy/v1/ml/timing-forecast/spec` (signed-in user) | Implemented |
| LLM tool call | `ml.tool.TOOL_SPEC` (OpenAI-compatible `function` with JSON schema, name `ml_timing_forecast`) | Planned: the model asks for it (for example during chat, "what if we start on the 1st?") |

**Request** (`POST`): `{"domain": "FMCG", "subdomain": "Snacks", "objective": "Awareness", "market": "US", "flight_start": "2026-11-15", "flight_days": 30}`. `domain` and `flight_start` are required.

**Response 200**: `{tool, tool_version, status: "ok", inputs, layers: {observed, analysed, proposed, justified}, timing_ms}` (section 7).

**Errors** (shape `{"error": {"code", "message"}}`): `422 ML_INPUT_INVALID` (no `flight_start` or `domain`); `503 ML_UNAVAILABLE` (switched off, data file missing, model error); `401` without a session.

## 7. Four-layer output (CLAUDE.md, I-18)

| Layer | Content |
|---|---|
| Observed | Dataset version, file, row count, `data_kind: synthetic`, the brief inputs and the cells they came from (`IO Summary!B12` for the start), which inputs matched a known category |
| Analysed | Per-model holdout MAE and R², ensemble R², mean baseline, KPI index at the planned and the best start, each model's own best start and uplift, agreement, spread, the full start curve, segment ranks |
| Proposed | Recommended start and end, shift days and direction, projected uplift, top 2 per segment dimension, weakest value per dimension |
| Justified | Reasoning sentences with the numbers, labelled assumptions, confidence and its basis, risks, what would change the answer |

Everything the tool returns is a **projection**. It is stored and shown apart from observed performance (`plan.timing.kind = "projection"`; UI badge "projected").

## 8. How it reaches the plan

- **Payload.** `plan_payload` (and so the chat payload) gets `ml_timing_forecast`: status, inputs, proposed, short analysed facts (per model, agreement, holdout) and justified. Prompt `strategy_plan.md` names it as the fourth source and asks for `timing_recommendation` (`decision`, `start_date`, `end_date`, `shift_days`, `days_of_week`, `dayparts`, `devices`, `geo_regions`, `justification` with `ml_evidence`, `strategy_fit`, `risk`). The model may keep the brief date against the ML (small uplift, disagreement, a fixed launch date).
- **Plan document.** `plan.timing = {kind: "projection", ml: {…}, recommendation: {source, …}}`. `source` is `strategy_model_using_ml` when the LLM decided, or `ml_only` when it gave no timing. Layers: `observed.ml_timing`, `analysed.ml_timing`, `justified.timing`.
- **Chat.** A regenerated plan keeps the earlier timing unless the planner asked to change it.
- **UI.** Strategy plan view, "Timing (ML forecast)" after the line items: the adopted timing, the three models side by side with R², and strongest and weakest segments.
- **Not changed in v1:** the matrix maths, the checks, the Excel export (still N + 2 sheets), the stage strip.

## 9. Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `ML_TIMING_ENABLED` | `true` | Switch the step off without a deploy |
| `ML_TIMING_DATA_FILE` | `strategy_svc/data/ml_timing_history_v1.csv` | Training history |
| `ML_TIMING_MODEL_DIR` | `localOnly/strategy_svc/ml_models` | Saved model bundles (git-ignored) |
| `ML_TIMING_MODELS` | `lightgbm,random_forest,neural_net` | Models in the ensemble |
| `ML_TIMING_SEED` | `42` | Seed for split, models and segment grid |
| `ML_TIMING_HOLDOUT_SHARE` | `0.2` | Holdout share for the model card |
| `ML_START_SHIFT_MAX_DAYS` | `14` | Largest start shift considered, either way |
| `ML_MIN_UPLIFT_PCT` | `2` | Smallest uplift that justifies a shift |
| `ML_SHIFT_PENALTY_PCT_PER_DAY` | `0.1` | Score cost per day of shift |
| `ML_SEGMENT_SAMPLES` | `48` | Segments per insertion order in the grid (speed vs. stability) |
| `ML_FORECAST_TIMEOUT_SECONDS` | `10` | Most the run waits for the forecast |

New packages: `scikit-learn`, `lightgbm`, `joblib` (in `platform_svc/requirements.txt` and `deployment/docker/requirements-runtime.txt`). No GPU, no PyTorch.

## 10. Deep learning: what to use next

The MLP above is the deep-learning entry point that fits today's data and time budget. Where a larger network earns its cost:

| Use | Network | What it gives | When |
|---|---|---|---|
| **Timing and segment forecast (this tool)** | **Entity-embedding MLP** (one learned vector per domain, subdomain, daypart, device, geography, …; PyTorch, about 50k parameters) | Learns that similar subdomains and markets behave alike, so it generalises to new combinations; embeddings can be reused to find "campaigns like this one". Scores in milliseconds | Recommended **first DL upgrade** once real history passes about 20k rows |
| **Optimization pacing and KPI forecast** (optimization service: next 15 days per line item) | **N-HiTS** (or Temporal Fusion Transformer if explainability per feature is needed) | Multi-horizon daily forecast of spend, CPM and KPI per line item from the first 15 days, with quantiles; TFT's attention shows which inputs drove it | When daily delivery history per line item is available (optimization v2) |
| **Budget allocation** | **Neural response curves** (one monotone, saturating curve per channel × stage, trained jointly) | Diminishing-returns curves the optimizer can maximise under the budget constraint, so the 3×3 matrix is computed, then explained by the LLM | After the timing tool; needs spend-and-outcome history per channel |

Recommendation (D-106, Proposed): keep the three-model ensemble for v1; next build the **entity-embedding MLP** for this tool and **N-HiTS** for optimization pacing.

## 11. Governance, privacy and guardrails

- No client data in v1: the history is synthetic. Before real history is used, the same allow-list and group-size rules as the SLM (`doc/governance/18_slm_learning_anonymisation.md`) apply: domain, subdomain, market and dates only, no company or brand, segments aggregated (gender and age are audience segments, never people). Question Q-093.
- The ML step only reads; it writes nothing to a media platform and nothing to the database except the plan document, which goes through the normal approval.
- Traceability: the dataset version, data SHA-256 (in the model card), seed, model list, metrics and timing are stored in `plan.timing` and `runs.params_json` (`reference.ml_forecast`); the audit event `plan_generated` carries `ml_timing` status.
- The forecast is labelled a projection everywhere and never mixed with observed performance.

## 12. Tests

`strategy_svc/tests/test_ml_timing.py`: 24 columns × 1,000 rows; four layers and three models; shift inside the window; ensemble beats the mean baseline; a mistimed electronics launch moves earlier; unknown domain is `low`; missing date and switched-off flag give `unavailable`; a zero timeout gives `unavailable`; warm call under the timeout; brief cells give the arguments (`IO Summary!B12`); plan section falls back to `ml_only`; tool spec shape. `test_strategy_api.py`: DS01 plan carries `plan.timing`; the HTTP route returns four layers and `422` for bad input.

## 13. Limits

- Synthetic data: the models learn the effects we built in. Real accuracy is unknown until real history is used (Q-093).
- Segment ranks change one dimension at a time; interactions (mobile × prime night) are inside the models but not listed.
- The start window is ±14 days by design; a better date further away is not proposed.
- A brief with no flight start gives `unavailable`; the plan then follows the brief and the playbook.
