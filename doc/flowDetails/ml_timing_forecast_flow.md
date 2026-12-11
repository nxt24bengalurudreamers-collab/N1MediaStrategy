# Flow — ML timing forecast inside the strategy run (v1)

Status: **Built 2026-12-11 (I-67); Proposed until owner review (D-102 to D-106).** Diagram: `doc/flowDetails/ml_timing_forecast_flow.drawio`. Design: `doc/architecture/21_ml_timing_forecast_v1.md`. Parent flow: `doc/flowDetails/strategy_run_flow.md` (steps 5 and 6).

## Trigger

A strategy run finishes `extracting_text`. Also: a signed-in caller posts to the tool route (step 12).

## Steps

| # | Thread | Step | Code | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Main | Build tool arguments: domain, subdomain, objective, market from the profile; flight start, end and days from the brief cells (with their cell addresses) | `ml.tool.args_from_brief` | — | Cell map |
| 2 | Main | Submit the tool to the ML thread pool; the timeout clock starts | `ml.tool.submit` | — | — |
| 3 | Main | Load playbook, fetch memory (unchanged, runs while the ML works) | `services.context`, `services.memory` | — | Playbook, memory workbook |
| 4 | ML | Gate: `ML_TIMING_ENABLED`; gate: domain and flight start present | `ml.tool.run_tool`, `ml.forecast.normalise_inputs` | — | — |
| 5 | ML | Get fitted models: in memory → saved bundle (data SHA-256 key) → train three models and save | `ml.models.trained` | `ML_TIMING_MODEL_DIR/ml_timing_models_<key>.joblib` (first time only) | `ML_TIMING_DATA_FILE` |
| 6 | ML | Score 29 start dates (±14 days) × 432 segments × 3 models; ensemble mean | `ml.forecast._date_curve` | — | — |
| 7 | ML | Best start after the per-day penalty; shift only if uplift ≥ `ML_MIN_UPLIFT_PCT` | `ml.forecast.forecast` | — | — |
| 8 | ML | Rank 8 segment dimensions at the chosen start; build four layers and confidence | `ml.forecast._segment_ranks` | — | — |
| 9 | Main | Collect the result, waiting at most what is left of `ML_FORECAST_TIMEOUT_SECONDS`; store it | `ml.tool.collect`, `services.pipeline` | `runs.params_json` → `reference.ml_forecast`; stage detail "ML timing: …" | — |
| 10 | Main | Plan model call with `ml_timing_forecast` in the payload; the model returns `timing_recommendation` | `services.payload.plan_payload`, prompt `strategy_plan.md` | `llm_calls` | — |
| 11 | Main | Assemble `plan.timing` (projection, ML block, adopted recommendation) and the ML parts of the four layers | `services.plan.assemble`, `ml.tool.plan_section` | `plan_versions`, `reasoning_traces` | — |
| 12 | API | `POST /api/strategy/v1/ml/timing-forecast` runs steps 4 to 8 synchronously; `GET …/spec` returns the tool definition | `api.routes` | — | — |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| `ML_TIMING_ENABLED` true? | Continue | `status: unavailable`; plan goes on without it |
| Domain and flight start present? | Continue | `unavailable` (input); route answers `422 ML_INPUT_INVALID` |
| Models in memory for this data file? | Score | Look for the saved bundle |
| Saved bundle exists and loads? | Load (about 0.2 s) | Train (about 7 s) and save |
| Uplift at the best start ≥ `ML_MIN_UPLIFT_PCT`? | Propose the shift (never beyond ±`ML_START_SHIFT_MAX_DAYS`) | Keep the brief date |
| Result within `ML_FORECAST_TIMEOUT_SECONDS`? | Use it | `unavailable` (timeout); run continues |
| Model returned `timing_recommendation`? | `source: strategy_model_using_ml` | `source: ml_only` |

## Error exits

None of them stops the run. Every ML failure becomes `{"status": "unavailable", "reason": …}` in `plan.timing.ml`, the stage detail says why, and the UI shows "ML forecast unavailable". The HTTP route maps input errors to `422 ML_INPUT_INVALID` and others to `503 ML_UNAVAILABLE`, in the standard error envelope.

## Async boundaries

One thread pool (`ml-timing`, 2 workers). No queue, no retry: a timed-out forecast is dropped for that run (the thread finishes and its models stay cached). Training at service start-up runs on the same pool (`warm_up`).
