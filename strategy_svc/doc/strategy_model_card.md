# Model card: Strategy (UC-1, V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: AIG-03 (support), DOC-10 (support), EXP-01 (support)
Owner role: Strategy developer (facts), product owner (intended use and limits)

This card describes an AI **use** (an LLM behind code checks), not a model the team trained. Sources: `strategy_svc/README.md`, `strategy_svc/src/strategy_svc/services/pipeline.py`, `services/plan.py`, `services/payload.py`, `services/chat.py`, `strategy_svc/prompts/`, `doc/data/strategy_brief_refinement_v1.md`, `doc/architecture/12_v1_demo_build_spec.md` section 10.

## 1. Intended use

- A Dentsu planner uploads a client media brief (Excel). The system proposes one plan: a channel x funnel-stage insertion order matrix (search, social, programmatic x awareness, consideration, conversion by default), line items per insertion order, and refined brief cells, each with a justification.
- The planner reviews, challenges in chat, and approves. Approval produces an Excel plan. **The system never writes to an ad platform.**
- Users: planners (role `end_user`) and Dentsu admins, in the client environment shown in the top bar.

## 2. Out-of-scope uses

- Real client data in V1 (synthetic demo only).
- Automatic execution, bidding or any change in DV360 or another platform.
- Briefs in PDF or Word (`UNSUPPORTED_FORMAT`; planned for V2).
- Decisions about individuals, audience profiling from personal data, or sensitive ad categories.
- Using projections as forecasts with a guarantee. They are assumption-based.
- Changing the client's total budget (blocked in code, `BUDGET_CHANGED`).

## 3. Inputs

| Input | Source | Notes |
|---|---|---|
| Media brief workbook (`.xlsx`, `.xlsm`) | Planner upload | PII scan before storage (see section 7 for an `.xlsm` caveat) |
| Brief profile (advertiser, brand, domain, subdomain, market, objective, currency, total budget with source cell) | Read by code (`ingest/profile.py`) | The total budget is taken from the brief by code; the model's total is used only if the cell it names holds that number (`resolve_total`) |
| Playbook | `STRATEGY_PLAYBOOK_FILE` (default `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx`) | Agency planning rules; the model cites slides |
| Historical memory | `STRATEGY_MEMORY_FILE` (default `strategy_svc/data/historical_memory_v1.xlsx`), up to `STRATEGY_MEMORY_MAX_ROWS` (15) rows, domain match | Synthetic past campaigns with learnings |
| Chat message | Planner, max 2,000 characters | Not PII-scanned |

## 4. Outputs

- Plan document `strategy_plan.v2` per version: split journey (client, AI v1, current), matrix in % and budget, matrix justifications, insertion orders and line items, refined brief cell changes, memory used, projections, four layers, validation (`doc/data/data_dictionary_v1.md` section 3).
- Chat reply with four layers; optionally a new plan version.
- After approval: `strategy_final_plan_<run_id>.xlsx` (original sheets with changed cells marked, "AI Insertion Order Matrix", "AI Line Items", approval details, "Why this plan (four layers)") from `strategy_svc/src/strategy_svc/export/excel.py`.

## 5. Prompts and versions

| Prompt file | Purpose | Version |
|---|---|---|
| `strategy_svc/prompts/strategy_plan.md` | Matrix, justifications, proposed and justified layers | `strategy.v2` |
| `strategy_svc/prompts/strategy_line_items.md` | Line items per insertion order | `strategy.v2` |
| `strategy_svc/prompts/strategy_brief_changes.md` | Refined brief cells | `strategy.v2` |
| `strategy_svc/prompts/strategy_chat.md` | Chat answer or regenerated plan | `strategy.v2` |

`PROMPT_VERSION = "strategy.v2"` and `SCHEMA_VERSION = "strategy_plan.v2"` in `strategy_svc/src/strategy_svc/models/constants.py`. Every call stores `prompt_version` and `prompt_sha256` in `llm_calls`. Note: `strategy_svc/README.md` and `prompts/README.md` still say `strategy.v1` (stale).

## 6. Providers

- Adapters: `mock`, `openrouter`, `dentsu_gpt` (Dentsu GPT-compatible gateway), `bedrock`, `gcp_vertex` (`platform_svc/src/platform_svc/llm/core.py`). Chosen by `LLM_PROVIDER`; optional `LLM_FALLBACK_PROVIDER`.
- Code default is `mock`. `strategy_svc/.env.example` sets `openrouter` with model `openai/gpt-4o-mini`. On 2026-12-11 the local demo used OpenRouter `openai/gpt-4o-mini` with the mock as fallback (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md`).
- Retries: `LLM_MAX_RETRIES` (default 2) for transient errors; then the fallback. A fallback answer is stored with `fallback = true` and shown as "(fallback used)" in the UI.
- Settings: temperature 0 in the external adapters (evidence doc check 31); `LLM_MAX_OUTPUT_TOKENS`, `LLM_TIMEOUT_SECONDS`.

## 7. Guardrails (in code, not left to the model)

| Guardrail | Where | Effect |
|---|---|---|
| Output shape check, one repair attempt | `pipeline.ask`, `plan.strategy_errors` | Still wrong: run `needs_review`, `LLM_INVALID_OUTPUT` |
| Matrix adds to 100% and allocations within the total (tolerance 0.5 currency units) | `plan.checks` | `BUDGET_EXCEEDED`, version saved as invalid, not approvable |
| Line items add to their insertion order | `plan.checks` | `BUDGET_EXCEEDED` |
| Total budget cell never changed | `plan.checks` | `BUDGET_CHANGED` |
| Total budget must be found | `pipeline.resolve_total` | `BUDGET_NOT_FOUND` |
| Justification length 3 to 6 sentences | `plan.checks` | Warning only |
| Four layers stored for every version | `platform_svc/.../plan_runs.py` `save_version` | Four `reasoning_traces` rows per version |
| Human approval of the exact version | `plan_runs.py` `approve` | `approvals` row with `plan_sha256`; export only after approval |
| PII scan on upload | `platform_svc/.../services/pii.py` | `PII_BLOCKED`. The scan opens only `.xlsx` as a workbook; an `.xlsm` file is read as text by `_tabular_for_scan` (`routes_platform.py`), so its cells are likely **not** scanned. Not verified by test |

## 8. Evaluation status

- Unit and API tests: `strategy_svc/tests/test_strategy_units.py` (17 tests), `test_strategy_api.py` (6), plus `tests/test_v1_e2e.py`. They use the mock provider.
- Fixtures: `strategy_svc/fixtures/` (expected DS01 and DS02 numbers).
- **Not done:** evaluation set against a real model, faithfulness spot checks (EXP-10), red-team tests (prompt injection through brief cells or chat, TST-10), regression on prompt or model change (TST-13).

## 9. Known limits

- Synthetic data only; memory is synthetic and matched by domain, not semantically.
- The full brief text (every non-empty cell) is sent to the model. A personal identifier that escapes the scan would reach the provider.
- Model may give generic reasoning; the planner must check it.
- Channels and stages are fixed by `STRATEGY_CHANNELS` and `STRATEGY_FUNNEL_STAGES`.
- No cost or token tracking per call.

## Gaps and open actions

1. Confirm by test whether `.xlsm` uploads are PII-scanned; fix or stop accepting `.xlsm`. Owner: platform developer. Decision: product owner.
2. Build an evaluation set and a red-team set (TST-10, TST-13). Owner: strategy developer.
3. Update stale prompt version text in `strategy_svc/README.md` and `prompts/README.md` (edit not made: add-only round).
4. Record the provider's data-use terms for OpenRouter and the chosen model (LEG-04). Owner: product owner.
5. Add token and cost fields to `llm_calls` (OBS-13).
