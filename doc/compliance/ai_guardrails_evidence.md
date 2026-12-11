# AI guardrails and explainability: check-by-check evidence

Status: Draft (added 2026-12-11)
Checklist items covered: AIG-04 to AIG-20, EXP-01 to EXP-12
Owner role: Engineering lead (evidence); AI governance lead (status decision)

Method: code read on branch `sd_v1` on 2026-12-11, test run of the same day (`doc/compliance/test_inventory_and_results_2026-12-11.md`), and the read-only database checks in `doc/compliance/2026-12-11_evidence_db_and_code_checks.md` (cited as "DB check n"). Status words: **Implemented**, **Partial**, **Missing**, **Not verified**.

## 1. AI governance and guardrails (AIG)

| ID | Check | Status | Evidence | Gap |
|---|---|---|---|---|
| AIG-04 | Provider and model from config and an approved list | Partial | `LLM_PROVIDER`, `LLM_FALLBACK_PROVIDER`, `LLM_MODEL`, `OPENROUTER_MODEL` read from env (`platform_svc/src/platform_svc/common/settings.py:49-61`); provider names fixed list `PROVIDER_NAMES` (`platform_svc/src/platform_svc/llm/core.py:18`); unknown provider raises (`core.py:65`). Real provider without model reports `LLM_NOT_CONFIGURED` (test `platform_svc/tests/test_openrouter.py::test_model_stays_unset_for_a_real_provider_without_a_slug`) | No approved model list; any slug accepted. No rule that a model change re-runs the evaluation set |
| AIG-05 | Prompts versioned; call records version or hash | Implemented | Prompt files in repo with version in title (`doc/compliance/ai_prompt_inventory.md`); `prompt_version` and `prompt_sha256` on every `llm_calls` row (`platform_svc/src/platform_svc/services/plan_runs.py:184-214`); DB check 8: always set | Prompt file README text is stale (`strategy_svc/prompts/README.md` says `strategy.v1`; `optimization_svc/prompts/README.md` says `optimization.v1`) |
| AIG-06 | Settings recorded for reproducibility | Partial | Temperature 0 in all adapters (`openrouter.py:58`, `dentsu.py:37`, `bedrock.py:36`, `gcp.py:60`); model and provider per call and per plan (`plan_meta.provider`); prompt and response stored (`prompt_uri`, `response_uri`) | Temperature and max tokens are not stored per call; served model only |
| AIG-07 | Output schema validation | Partial | Strategy: `strategy_errors`, `line_item_errors` (`strategy_svc/src/strategy_svc/services/plan.py:61-119`); optimization: `body_errors` (`optimization_svc/src/optimization_svc/services/proposal.py:56-110`); chat: JSON schema `platform_svc/schemas/chat_response_schema_v1.json` via `schema_errors`. One repair retry, then invalid version saved and run `needs_review` (`strategy_svc/.../pipeline.py:38-56,174-183`). Only the latest valid version can be approved (`plan_runs.py:521-527`). DB check 3: 2 invalid versions recorded | `platform_svc/schemas/plan_schema_v1.json` is not used in code (no caller of `plan_schema()`); `validation.schema_valid` is set `True` by code, not by a schema run |
| AIG-08 | Numbers traced; no invented figures | Partial | Code computes all money (D-059); prompts: "Use only numbers from the input" (`optimization_svc/prompts/optimization_plan.md` rule 1), "a number is from the brief, from memory, or a labelled assumption" (`strategy_svc/prompts/strategy_plan.md` rules) | No per-number `inputs[]` link; no automated check that narrative numbers match data |
| AIG-09 | Budget kept exactly, in code | Implemented | Strategy: `normalise_pct`, `split_amount`, `matrix_pct` put rounding on the largest cell so totals are exact (`plan.py:163-200`); blocking `BUDGET_EXCEEDED`, `BUDGET_CHANGED` (`plan.py:361-386`). Optimization: `_allocate` reconciles to the remaining budget to the cent (`proposal.py:145-185`); blocking checks (`proposal.py:362-384`). Tests: `strategy_svc/tests/test_strategy_units.py::test_money_helpers_add_up_exactly`, `::test_changing_the_total_budget_cell_is_blocked`, `::test_planner_totals_are_applied_exactly`; `optimization_svc/tests/test_proposal_and_memory.py::test_code_rescales_a_model_allocation_that_misses_the_remaining_budget`, `::test_mock_body_passes_the_contract_and_assembles_within_budget` | Tolerance 0.5 currency units in checks (`TOLERANCE`), allocation itself is exact |
| AIG-10 | Constraint guardrails evaluated and shown | Partial | Optimization: viewability evaluated per non-CTV line; IVT and brand safety shown `not_evaluated` with a note (`optimization_svc/src/optimization_svc/analytics/pacing.py:156-169`); step size warning above `MAX_STEP_SIZE_PCT` (`proposal.py:226-228`); UI guardrail section (`frontend_svc/src/components/PlanOutput.jsx:39`) | Strategy flow: guardrails only as a prompt rule, no code evaluation, no guardrail section in UI. IVT and brand-safety data not in v1 inputs |
| AIG-11 | No write-back to media platforms | Implemented | No DV360 or ad-platform client in requirements or code (code search for `displayvideo`, `googleapis` only finds Vertex AI); DB check 30; export note "the engine never writes to it" (`optimization_svc/src/optimization_svc/export/excel.py:166`) | Cloud secret store contents not verified |
| AIG-12 | Kill switch per tenant | Missing | Designed as G-20 `AI_RUNS_ENABLED` (`doc/governance/11_governance_guardrails.md`); no such variable in code | Build switch per tenant and a test |
| AIG-13 | Content safety in chat | Missing | Chat prompts have no refusal or toxicity rule (`strategy_svc/prompts/strategy_chat.md`, `optimization_svc/prompts/optimization_chat.md`); message length capped at 2,000 (`platform_svc/src/platform_svc/models/requests.py:13-14`) | Add refusal rules and tests (`doc/compliance/test_red_team_and_safety_test_plan.md`) |
| AIG-14 | Human approval before any use | Implemented | `approvals` row with approver, time, plan version, plan hash (`plan_runs.py:474-478`); export 409 `APPROVAL_REQUIRED` before approval (`plan_runs.py:509-510`). Tests: `strategy_svc/tests/test_strategy_api.py::test_export_is_gated_until_approval_then_has_n_plus_2_sheets`. DB checks 4, 5 | — |
| AIG-15 | Pushback and override captured | Partial | Chat redirect makes a new version with `change_request` and `parent_version` (`plan_runs.py:144-171`); audit `chat_turn`, `plan_regenerated` | No reason codes, no reject decision, no self-approval block (`doc/compliance/ai_impact_assessment.md` section 3) |
| AIG-16 | Over-reliance reduced | Partial | Pop-up with highlights and warnings; "Let me review once again" has focus (`frontend_svc/src/components/ApproveModal.jsx:74-76`) | No confidence or risks in pop-up; UI screenshot not taken |
| AIG-17 | Provider failure and fallback | Implemented | Retries on transient errors, labelled fallback `fallback=index > 0` (`core.py:72-101`); `llm_calls.status = fallback`, `runs.fallback` (`plan_runs.py:194-211`); user sees error code (`plan_runs.py:230-235`). Tests: `platform_svc/tests/test_platform.py::test_fallback_answer_is_labelled`, `::test_transient_errors_retry_then_fail`, `test_openrouter.py::test_503_retries_then_falls_back_and_is_labelled`. DB check 8 | Demo env sets `LLM_FALLBACK_PROVIDER=none` |
| AIG-18 | Confidence shown; low confidence flagged | Partial | Strategy and optimization `justified.confidence` from the model; optimization UI shows it (`frontend_svc/src/components/OptimizationOutput.jsx:195`) | Not computed or calibrated; no flag before approval |
| AIG-19 | Bias check on recommendations | Missing | No review record | See impact assessment R3 |
| AIG-20 | Quality drift monitoring | Missing | Protocol drafted in `doc/compliance/test_ai_evaluation_protocol.md`; no evaluation history | Needs scheduled runs |

## 2. Explainability and four-layer output (EXP)

| ID | Check | Status | Evidence | Gap |
|---|---|---|---|---|
| EXP-01 | Four layers stored for every output | Partial | `save_version` writes four `reasoning_traces` rows (`plan_runs.py:162-167`); observed and analysed built by code, proposed and justified from the model; model must give `proposed.summary` and `justified.reasoning` (`plan.py:93-99`). Chat schema requires four layer keys. DB checks 1, 2 | `four_layers_missing()` (`platform_svc/src/platform_svc/schemas/plan_contract.py:37-39`) is never called; chat layers may be empty arrays (no `minItems`) |
| EXP-02 | Observed layer specific | Partial | Strategy observed: brief file, sheets, profile with source cells, memory ids, playbook (`plan.py:339-344`). Optimization observed: dataset, source files with hashes, `as_of`, delivery per line (`proposal.py:324-330`) | No row ids for strategy (cell addresses instead) |
| EXP-03 | Analysed layer shows calculations | Partial | Optimization: pacing %, KPI index to date and trailing, code signal (`proposal.py:331-341`). Strategy: split changes vs client, `budget_check` text (`plan.py:345-351`) | Formulas are named, not shown with inputs |
| EXP-04 | Proposed layer numbers and constraints | Implemented (optimization), Partial (strategy) | Optimization `proposed.constraints` lists budget, spend fixed, total, approval (`proposal.py:347-350`) | Strategy proposed layer has summary and highlights only |
| EXP-05 | Justified layer complete | Partial | Fields: reasoning, assumptions, confidence, risks, what_would_change, playbook and memory refs (`proposal.py:351-354`; strategy prompt shape). Warnings when citations missing (`proposal.py:269-277`) | Only `reasoning` is required; others can be empty |
| EXP-06 | Observed and projected separate | Implemented | `projections` separate key; UI box "projected, assumption-based" (`frontend_svc/src/components/PlanSections.jsx:140-148`); Excel "Projected (assumption-based, not observed)" (`strategy_svc/src/strategy_svc/export/excel.py:181`; `optimization_svc/src/optimization_svc/export/excel.py:136`) | Screenshots not captured |
| EXP-07 | Each proposed number links to inputs | Missing | No `inputs[]` in plan documents built by code; optimization uses free-text `evidence` | — |
| EXP-08 | Changes between versions explained | Partial | `change_request`, `parent_version` per version; `split_journey` (client, AI first, current) in strategy (`plan.py:324-325`); planner context first in reasoning (doc 19 section 2) | No version diff view |
| EXP-09 | Reasoning carried into export | Implemented | Strategy: changed cells with comment and reasoning columns, matrix justifications, line-item justifications (`strategy_svc/src/strategy_svc/export/excel.py:80-88,155-197`); optimization: verdict, reasoning, assumptions, risks, projections (`optimization_svc/src/optimization_svc/export/excel.py:117-137`) | — |
| EXP-10 | Stated reasons match numbers | Missing | Warnings for divergent verdict only (`proposal.py:255-257`) | No spot-check record |
| EXP-11 | Plain-language explanations | Not verified | Prompts ask for plain text for planners | No SME review |
| EXP-12 | Explainable from export alone | Not verified | Export carries reasoning (EXP-09) | No walkthrough record |

## 3. Summary

| Status | AIG | EXP |
|---|---|---|
| Implemented | 05, 09, 11, 14, 17 | 06, 09 (04 for optimization) |
| Partial | 04, 06, 07, 08, 10, 15, 16, 18 | 01, 02, 03, 04, 05, 08 |
| Missing | 12, 13, 19, 20 | 07, 10 |
| Not verified | — | 11, 12 |

## Gaps and open actions

1. Call the unused plan schema and `four_layers_missing()` in both pipelines, or retire them in the docs (AIG-07, EXP-01).
2. Build the kill switch (AIG-12) and chat refusal rules (AIG-13).
3. Add strategy guardrail evaluation in code (AIG-10).
4. Add per-number input links (EXP-07) and a faithfulness spot check (EXP-10).
5. Capture UI and export screenshots for EXP-06, AIG-16.
6. Product-owner decision needed on whether model-reported confidence is acceptable (AIG-18).
