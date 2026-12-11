# Flow — Optimization v1 run (campaign folder to validated proposal)

Status: **Accepted 2026-12-11 (I-59).** Diagram: `doc/flowDetails/optimization_v1_flow.drawio`. Design: `doc/data/optimization_v1_pipeline.md`. Review chat, approval, memory and export: `doc/flowDetails/optimization_v1_review_memory_flow.md`. Supersedes `doc/flowDetails/optimization_run_flow.md` (daily file and quadrants). Containers: `frontend_svc`, `platform_svc` (auth, run engine, LLM adapters, shared tables), `optimization_svc`.

## Trigger

A planner in the Optimization tab chooses a campaign (use case) and clicks **Select and run**.

## Steps

| # | UI action / stage | API (method, path) and handler | Writes (owner) | Reads | Caller-visible error |
|---|---|---|---|---|---|
| 1 | Select folder | `POST /api/optimization/v1/campaign-folders/{folder_id}/select` → 201 `{upload_id, input_id, folder_name, brief_file, objective, manifest_sha256, files, pii_status, excluded_files}` (`api/routes.py`) | `uploads`, `optimization_inputs`, `audit_events` `campaign_folder_selected` (platform + optimization) | Folder under `CAMPAIGN_FOLDERS_ROOT`, `demo_use_cases.json` | 404 `NOT_FOUND` (not enabled / not on server), 422 `BRIEF_INVALID` |
| 2 | Start run | `POST /api/optimization/v1/runs` `{upload_id, use_case_id}` → 202 `{run_id, trace_id, status, status_url}` (`plan_runs.build_router`) | `runs` (queued, stages), `trace_links` `uses_input`, `audit_events` `run_started` | `uploads` | 404, 422 `VALIDATION_FAILED`, 422 `PII_BLOCKED` |
| 3 | Watch stages | `GET /api/optimization/v1/runs/{run_id}` every 1 s | — | `runs.stages_json` | 404 |
| 4 | `extracting_data` | `ingest.campaign_folder`: `read_brief`, `find_file`, `read_csv_table`, `sdf_settings` | `optimization_input_files` + `input_frames/<dataframe_id>.csv`; `trace_links` `contains_file`, `selected_input` | Brief, SDF IO/LI, creative, device, geography | run `failed`: `DATA_INVALID`, `BRIEF_INVALID`, `BUDGET_MISMATCH` |
| 5 | `building_pivots` | `analytics.pivots`: `dimension_pivot` ×3, `line_item_pivot`, `daily_pivot`, `dimension_highlights` | `optimization_kpi_tables`, `optimization_kpi_rows`, `pivots/*.csv`, `pivots/pivots.json`; `trace_links` `derived_from`; `runs.params_json` (pivot list) | DataFrames, `pivot_kpis_v1.json` | `failed` `INTERNAL_ERROR` |
| 6 | `analysing` | `analytics.pacing.analyse_to_date` | `optimization_analysis`, `analysis_to_date.json` | Brief, pivots, SDF | — |
| 7 | `loading_context` | `platform_svc.services.playbook.read_playbook`; `services.memory.ensure_seeded`, `fetch_similar(..., environment_id)` | `optimization_memory` (seed once), `trace_links` `used_memory`, `audit_events` `optimization_context_loaded`, `runs.params_json` (reference) | Playbook file, memory table | `failed` `PLAYBOOK_MISSING` |
| 8 | `calling_llm` | `platform_svc.llm.call_llm` (adapter from `LLM_PROVIDER`, fallback `LLM_FALLBACK_PROVIDER`, retries `LLM_MAX_RETRIES`, timeout `LLM_TIMEOUT_SECONDS`; flow `llm_adapter_failover_flow.md`) | `llm_calls`, `llm/<call_id>_prompt.txt`, `_response.txt`; `trace_links` `input_to_llm` | Payload (aggregates only) | `failed` with the provider code |
| 9 | `parsing_llm_output` | `services.proposal.parse_body` strict → repair once → lenient; `assemble` | `llm_calls` (repair) | — | `needs_review` `LLM_INVALID_OUTPUT` |
| 10 | `validating`, `saved` | `services.proposal.checks`; `pipeline.save_plan` | `plan_versions`, `reasoning_traces` ×4, `plan_v1.json`; `trace_links` `produced_by`, `cites_memory`; `runs.status` `succeeded`; `audit_events` `plan_generated` | — | `needs_review` `BUDGET_EXCEEDED` (invalid version kept) |
| 11 | Read output | `GET /runs/{id}/plan`, `/versions`, `/pivots`, `/analysis`, `/memory`, `/trace` | — | as above | 404 (other environment or not yet) |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Folder enabled for the environment and brief found | record input | 404 / 422 |
| Line item source file present (`OPTIMIZATION_LINE_ITEM_SOURCE`) | pivots | run failed `DATA_INVALID` |
| Playbook file found | call the model | run failed `PLAYBOOK_MISSING` |
| Provider answered (after retries and fallback) | parse | run failed (provider code) |
| Strict contract (4 blocks, every line, sum = remaining ±1%, verdict consistent, guardrail line fixed) | assemble | one repair call |
| Lenient contract after repair | assemble (reconcile + warnings) | `needs_review` `LLM_INVALID_OUTPUT` |
| Blocking budget checks | version valid, run succeeded | version invalid, `needs_review` |

## Asynchronous behaviour

The run is a daemon thread started by `plan_runs.launch`; every stage change is written to `runs` so polling works across processes. No queue in v1. A restart marks `queued`/`running` runs `failed` `INTERRUPTED` (`recover_interrupted`). No pause or stop in v1 (V2 candidate).

## Data sent to the model

Campaign facts, code-computed analysis, pivot aggregates, highlights, memory rows (same domain, own environment + seed), playbook text, constraints, output contract. Never raw report rows or personal data; PII-flagged files are excluded before reading.
