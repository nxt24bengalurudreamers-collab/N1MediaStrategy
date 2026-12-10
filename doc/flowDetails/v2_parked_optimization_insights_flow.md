# Flow — Optimization VERSION 2 (PARKED): insights, three options, chat dock

> **VERSION 2 — PARKED. DESIGN ONLY. DO NOT IMPLEMENT.** Owner instruction I-57 (2026-12-11). Nothing here is built. The V1 flow (`optimization_run_flow.md`) is unchanged and remains the contract for the running product.

Design: `doc/architecture/17_v2_parked_optimization_insights_and_three_options.md`. Diagram: `doc/flowDetails/v2_parked_optimization_insights_flow.drawio`. Containers: `frontend_svc`, `platform_svc`, `optimization_svc`. Database `media_engine_v2`.

## Trigger

With `FEATURE_OPTIMIZATION_V2=true`, a planner picks a campaign folder and clicks **Run**. With the flag off, the V1 flow runs.

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Run | `POST /api/optimization/v2/runs` (202, `{upload_id, use_case_id}` → `{run_id}`) | platform run engine, background thread | `runs`, `audit_events`, `trace_links` | `uploads` |
| 2 | (stages strip) | `GET /api/optimization/v2/runs/{run_id}` polled | platform | — | `runs` (`insights_ready`, `options_ready`) |
| 3 | — | internal: extract, pivots, analyse (V1 steps, unchanged) | optimization | KPI rows, analysis (as V1) | campaign folder |
| 4 | — | internal stage `building_insights` | optimization: chart payload from the analysis; quadrant history per checkpoint day | `optimization_insight_snapshots`, `optimization_quadrant_history`, `insights/<id>.json`, `trace_links` (`charted_from`) | analysis, KPI rows |
| 5 | Charts appear (chat dock minimised) | `GET /api/optimization/v2/runs/{run_id}/insights` | optimization | — | insight snapshot |
| 6 | — | internal stage `calling_llm` | `platform_svc.llm`, adapter from `LLM_PROVIDER`; prompt asks for three options | `llm_calls` | analysis view, playbook, memory |
| 7 | — | internal stages `parsing_llm_output`, `validating` | Schema check (one repair retry); code computes budgets and projections per option; checks per option; distinctness and recommendation checks | `plan_versions`, `optimization_options`, `reasoning_traces` (`option_id`), `trace_links` (`option_of`, `produced_by`) | — |
| 8 | Option cards and CH-11 appear | `GET /api/optimization/v2/runs/{run_id}/plan` | platform and optimization | — | plan version, options |
| 9 | Open dock, ask (optionally from a chart or an option) | `POST /api/optimization/v2/runs/{run_id}/chat` `{message, option_key?, chart_context?}` | optimization chat; may refine one option or all three | `chat_messages`, `llm_calls`, `plan_versions` and `optimization_options` (if regenerated), `trace_links` (`asked_about`) | plan, insights |
| 10 | Select option | `POST .../approval/preview` `{option_key}` | platform | — | latest plan, option |
| 11 | Approve | `POST .../approval` `{plan_version, option_key, decision, note?}` | platform | `approvals` (`option_id`, `note`), `audit_events`, `trace_links` (`selected_option`, `exported_as`), workbook | latest plan |
| 12 | Download | `GET .../export` | platform | — | workbook |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| `FEATURE_OPTIMIZATION_V2` true? | V2 flow | V1 flow |
| Insight payload built? | `insights_ready=true` | Warning `INSIGHTS_FAILED`; charts hidden; run continues |
| Model answered within `OPT_V2_LLM_TIMEOUT_S`? | Parse | Run `failed` (`LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`) |
| Schema valid and option count met? | Compute | One repair retry; still wrong → `needs_review` `LLM_INVALID_OUTPUT`, or warning `OPTIONS_INCOMPLETE` if some options are usable |
| At least one option valid? | Run `succeeded` | Run `needs_review` `NO_VALID_OPTION` |
| Chat asks for regeneration? | New plan version, checks again | Reply only |
| Option valid, latest version, run succeeded? | Approve | `409 STALE_PLAN_VERSION`, `409 STATE_CONFLICT`, `422 OPTION_INVALID` |

## Error exits (caller-visible)

| Code | Shape | Retry |
|---|---|---|
| `INSIGHTS_NOT_READY` | `409` on `GET .../insights` | Poll again |
| `INSIGHTS_FAILED` | Run warning; `500` envelope on `GET .../insights` | Rerun; the options still arrive |
| `OPTION_NOT_FOUND` | `404` envelope | Use a key from the plan |
| `OPTION_INVALID` | `422` envelope with the option's check codes | Pick a valid option or refine it in chat |
| `NO_VALID_OPTION`, `OPTIONS_INCOMPLETE`, `OPTIONS_NOT_DISTINCT` | Run state or warning | Ask in chat to regenerate |
| `LLM_*`, `STALE_PLAN_VERSION`, `STATE_CONFLICT`, `APPROVAL_REQUIRED` | As V1 | As V1 |

## Asynchronous boundaries

- The run is one background thread (as V1). Insights are written before the model call, so charts show while the model works.
- The UI polls the run every second; it reads insights once `insights_ready` is true and the plan once `options_ready` is true.
- Chat is synchronous and refused while the run is active.
