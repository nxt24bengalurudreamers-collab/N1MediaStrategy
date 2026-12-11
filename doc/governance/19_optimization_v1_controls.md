# 19 — Optimization v1 controls: traceability, explainability, observability, auditability, governance, guardrails

Status: **Implemented 2026-12-11 (owner instructions I-59, I-60).** Applies the cross-cutting rules (`11_` to `14_`) to the optimization v1 pipeline (`doc/data/optimization_v1_pipeline.md`). Every control names where it lives in code, where the evidence is stored, and the automated test that proves it.

## 1. Traceability (every object linked by id)

Table `trace_links` (`source_type, source_id, relation, target_type, target_id, actor_user_id, created_at`). Read with `GET /api/optimization/v1/runs/{run_id}/trace`.

| Relation | Source → target | Written by |
|---|---|---|
| `uses_input` | run → upload | `plan_runs.create_run` |
| `selected_input` | upload → optimization_input | `pipeline.run_pipeline` |
| `contains_file` | optimization_input → dataframe (one per SDF and dimension file) | `pipeline.persist_file` |
| `derived_from` | kpi_table → dataframe | `pipeline.persist_pivots` |
| `used_memory` | run → optimization_memory (every fetched row) | `pipeline.run_pipeline` |
| `input_to_llm` | kpi_table → llm_call (first and repair) | `pipeline.run_pipeline` |
| `produced_by` | plan_version → llm_call | `pipeline.save_plan` |
| `cites_memory` | plan_version → optimization_memory (rows the reasoning cites) | `pipeline.save_plan` |
| `replied_to`, `replied_with`, `answered_by`, `created_version` | chat messages, conversation, llm_call, plan_version | `plan_runs.post_chat` |
| `approved_as`, `exported_as` | plan_version → approval → export | `plan_runs.approve` |
| `added_memory` | approval → optimization_memory | `routes.on_approved` |

Identity and integrity: every input file has a sha256 (`optimization_input_files.file_sha256`), the folder a manifest sha256 (`uploads.sha256`), every plan version a sha256 (`plan_versions.plan_sha256`) that the approval records (`approvals.plan_sha256`) and the Excel prints (Approval sheet). Prompts and raw responses are kept per call (`llm_calls.prompt_uri`, `response_uri`, `prompt_sha256`, `prompt_version`).

Test: `optimization_svc/tests/test_optimization_api.py::test_trace_and_audit_cover_the_run` (all relations above present).

## 2. Explainability (four layers and reasoning)

| Control | Implementation |
|---|---|
| Four layers stored for every version, never fewer | `proposal.assemble` builds `layers.observed/analysed/proposed/justified`; `RunContext.save_version` writes four `reasoning_traces` rows |
| Observed vs projected kept apart | Projections only in `plan.projections` (UI: separate labelled box; Excel: "assumption-based, not observed") |
| Numbers computed by code, words by the model | Pacing, KPI indices, budgets, totals, stage split: code; narrative, verdict, reasoning: model; the plan marks `verdict.code_signal` and `agrees_with_code` |
| Reasoning backed by data, playbook and memory | Prompt rule 7; checks warn on missing playbook citation, missing or unknown memory citation, reasoning outside 5–10 lines |
| Chat answers in four layers | `chat_response_schema_v1.json` requires `layers`; stored in `chat_messages.layers_json` |
| Planner context visible in the reasoning | Chat regeneration puts the planner's message first in `reasoning.lines`; `plan.planner_inputs`; memory `planner_notes` |

Tests: `test_plan_has_the_four_major_blocks`, `test_mock_body_passes_the_contract_and_assembles_within_budget`, `test_divergent_verdict_and_unknown_memory_are_warned`.

## 3. Observability

| Signal | Where |
|---|---|
| Structured JSON logs (`log_event`): `run_status`, `stage_done`, `llm_call` (provider, status, latency, error code), `llm_attempt_failed`, `plan_version_saved`, `on_approved_failed`, `run_exception` (type only, no stack in API) | stdout of each container (`platform_svc.common.helpers.log_event`) |
| Stage timings and details | `runs.stages_json` (`started_at`, `finished_at`, `detail`), shown in the UI stage strip |
| LLM metrics | `llm_calls` (latency_ms, input_chars, output_chars, fallback, status); admin AI-ops view (`GET /api/platform/v1/admin/ai-ops`) |
| Run summary | `optimization_analysis` (spend, pacing, code signal, guardrail failures per run) |
| Request correlation | `request_id` on every API response and audit row; `trace_id` per run |

## 4. Auditability

Table `audit_events` (actor, environment, action, entity, request id, detail). Optimization actions: `campaign_folder_selected`, `run_started`, `optimization_context_loaded` (memory ids, basis, playbook), `plan_generated` (version, provider, fallback, verdict, code signal, memory cited), `chat_turn`, `plan_regenerated` (version, parent, verdict, valid), `run_needs_review`, `run_failed`, `plan_approved` (version, plan sha256), `export_created`, `export_downloaded`, `memory_row_added`, `post_approval_failed`. Approvals are rows in `approvals` with the approver and the exact plan hash. Test: `test_trace_and_audit_cover_the_run`.

## 5. Guardrails (hard rules)

| Rule | Enforcement | On breach |
|---|---|---|
| AI never writes to DV360 | No platform write client exists; Excel note and memory say people apply changes | — |
| Human approval before anything proceeds | Approval route only; latest valid version only; stale version rejected | 409 `STALE_PLAN_VERSION`, `STATE_CONFLICT` |
| Total budget unchanged; spend to date fixed; allocations = remaining budget; IO = sum of lines; no negative line | `proposal.checks` (blocking) after intent-preserving reconcile | version invalid, run `needs_review` `BUDGET_EXCEEDED` |
| Client guardrails from the brief (viewability minimum per non-CTV line) | `pacing.analyse_to_date`; strict check requires a cut or a settings fix on a failing line; warning before approval | repair turn; warning |
| Guardrails not measurable in v1 (IVT, brand safety) | Marked `not_evaluated` with a note, never shown as pass | — |
| Step-size guideline (`MAX_STEP_SIZE_PCT`) | Warning per line (v1: the human decides; D-083) | warning |
| Verdict consistency | Strict: a non-`no_need` verdict must change something; warning when the model differs from the code signal or moves money under `no_need` | repair / warning |
| No new line items | `body_errors` rejects unknown line ids | repair → `needs_review` |

## 6. Governance, privacy and security

| Control | Implementation |
|---|---|
| Tenant isolation | Every run read filtered by the caller's active environment; memory fetch for prompts reads seed rows plus the caller's environment only (`fetch_similar(..., environment_id)`); `GET /memory` the same. Test `test_memory_fetch_never_reads_another_environment`, `test_another_environment_cannot_read_the_run` |
| PII | Folder selection scans every CSV; flagged files excluded and listed (`excluded_files`), never read; the model gets aggregates only |
| Configuration, not code | Every threshold, file pattern, model and provider is an environment variable (`config.py`, `06_config_env_vars.md`) |
| Secrets | Provider keys only in git-ignored `.env` files; prompts and logs never contain keys |
| Model governance | Prompt files versioned (`optimization.v3`), prompt hash per call, provider and model per version, fallback labelled |
| Data provenance of memory | Seed rows labelled `synthetic_seed`; pipeline rows carry run, approval, version and approver |
| Failure isolation | A failure in the post-approval memory step never undoes the approval; it is logged and audited |

## 7. Testing and validation

`pytest` (93 tests at 2026-12-11) covers pivots, analysis, contract, reconcile, strict checks, memory seed, fetch, write, isolation, API flow, trace, audit and export round-trip (the optimized strategy file parses as a brief). Live check with OpenRouter recorded in `doc/progress/2026-12-11_progress.md`. Open validation items for domain experts: Q-079 to Q-083 in `doc/questions/domain_expert_questions.csv`.
