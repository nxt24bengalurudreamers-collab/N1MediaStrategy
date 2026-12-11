# AI prompt inventory

Status: Draft (added 2026-12-11)
Checklist items covered: AIG-05 (supports PRV-05, AIG-08, AIG-13)
Owner role: Model and prompt owner (engineering lead)

Every prompt the services send to an LLM, read from the code on 2026-12-11. The system prompt is the file; the user message is a JSON payload built in code. Each call stores `prompt_version` and `prompt_sha256` (sha256 of system + user text) in `llm_calls` (`platform_svc/src/platform_svc/services/plan_runs.py:184-214`; hash function `platform_svc/src/platform_svc/llm/core.py:68-69`). The full prompt and response text are kept per call in the run's output folder (`llm/<call_id>_prompt.txt`, `_response.txt`).

## 1. Prompt files

| # | File | Purpose (`llm_calls.purpose`) | Version in code | Version in file title | Read by |
|---|---|---|---|---|---|
| P1 | `strategy_svc/prompts/strategy_plan.md` | `strategy_plan`: 3x3 matrix in percent, 15 justifications, client split, projections, proposed and justified layers | `strategy.v2` (`strategy_svc/src/strategy_svc/models/constants.py:4`) | strategy.v2 | `strategy_svc/src/strategy_svc/services/pipeline.py:151` |
| P2 | `strategy_svc/prompts/strategy_line_items.md` | `strategy_line_items`: 2 line items per insertion order with justifications | `strategy.v2` | strategy.v2 | `pipeline.py:64` |
| P3 | `strategy_svc/prompts/strategy_brief_changes.md` | `strategy_brief_changes`: refined brief cells with reasoning | `strategy.v2` | strategy.v2 | `pipeline.py:88` |
| P4 | `strategy_svc/prompts/strategy_chat.md` | `strategy_chat`: answer, or regenerated plan body | `strategy.v2` | strategy.v2 | `strategy_svc/src/strategy_svc/services/chat.py:52` |
| P5 | `optimization_svc/prompts/optimization_plan.md` | `optimization_plan`: analysis summary, verdict, reasoning, proposal, projections | `optimization.v4` (`optimization_svc/src/optimization_svc/services/proposal.py:20`) | none in file | `optimization_svc/src/optimization_svc/services/pipeline.py:292` |
| P6 | `optimization_svc/prompts/optimization_chat.md` | `optimization_chat`: answer, or regenerated proposal | `optimization.v4` | none in file | `optimization_svc/src/optimization_svc/services/chat.py:29` |
| — | `optimization_svc/prompts/recommendations_hints.txt` | Not sent to any model (no reference in code) | — | — | none |

Older versions seen in stored calls (`strategy.v1`, `optimization.v1`, `optimization.v2`; DB check 8 in `doc/compliance/2026-12-11_evidence_db_and_code_checks.md`) have no archived prompt file; only the per-call prompt text in the run folder keeps them.

## 2. What goes into each payload (allow-list evidence)

| Prompt | Fields in the user payload | Built in | Personal-data control |
|---|---|---|---|
| P1 | `task`, `prompt_version`, `matrix_definition`, `brief_file`, `brief_profile_read_by_code`, `brief_profile_cells`, `total_budget`, `media_brief_text` (every brief cell), `playbook` (whole text), `historical_memory` (basis, domains, code benchmark, campaign fields listed in `_memory_for_prompt`), `output_contract` | `strategy_svc/src/strategy_svc/services/payload.py:20-45` | Brief passed the upload PII scan; memory is synthetic. Brief text is sent whole: **not an allow-list** |
| P2 | `insertion_orders` (key, share, budget, why), `slots_to_fill`, `plan_summary`, brief profile and text, playbook, memory (id, brand, subdomain, objective, KPI results, learnings), `previous_line_items` | `payload.py:48-75` | as P1 |
| P3 | brief profile and text, `total_budget_cell`, `client_split_pct`, `plan_split_pct`, `plan_channel_budgets`, `plan_matrix`, `plan_reasoning`, memory (id, brand, KPI results, learnings), `previous_cell_changes` | `payload.py:78-104` | as P1 |
| P4 | P1 fields plus `current_plan` (fields in `current_plan_for_prompt`), last 10 chat messages, `user_message` | `payload.py:107-134`; history `plan_runs.py:401-403` | Chat text is not scanned for PII |
| P5 | `campaign` (advertiser, vertical, market, objective, flight, currency), `analysis_to_date` (9 named keys), `dimension_pivots` (15 allowed columns per row in `_pivot_for_llm`), `dimension_highlights`, `historical_memory` (16 fields in `MEMORY_FIELDS`), `playbook_text` (capped at `OPTIMIZATION_PLAYBOOK_MAX_CHARS`), `constraints`, `output_contract` | `optimization_svc/src/optimization_svc/services/payload.py:15-62` | Allow-list of aggregate fields; flagged files excluded at folder selection |
| P6 | P5 fields plus `user_message`, `history`, `current_plan` (version, verdict, headline, reasoning, allocation, dimension actions) | `optimization_svc/src/optimization_svc/services/chat.py:30-40` | Chat text is not scanned; `planner_notes` from approved runs re-enter P5/P6 through memory |

## 3. Output contracts

| Prompt | Contract | Checked by |
|---|---|---|
| P1 | JSON keys `brief_profile`, `evidence_summary`, `matrix_pct`, `matrix_justification`, `client_split`, `projections`, `layers` | `strategy_errors` (`strategy_svc/src/strategy_svc/services/plan.py:61-99`) |
| P2 | `{"line_items": [...]}` one per slot | `line_item_errors` (`plan.py:102-114`) |
| P3 | `{"cell_changes": [{sheet, cell, new_value, reasoning}]}` | `brief_change_errors` (`pipeline.py:69-78`); unknown cells dropped, total budget cell blocked (`plan.py:217-242,376-378`) |
| P4, P6 | `{reply, layers{observed, analysed, proposed, justified}, regenerate_plan, plan}` | JSON schema `platform_svc/schemas/chat_response_schema_v1.json` via `schema_errors` |
| P5 | `OUTPUT_CONTRACT` (`proposal.py:23-40`) | `body_errors` (`proposal.py:56-110`) |

## 4. Safety text present in prompts

| Rule | P1 | P2 | P3 | P4 | P5 | P6 |
|---|---|---|---|---|---|---|
| No personal data | yes | yes | yes | yes | no | no |
| Do not invent facts / use only input numbers | yes | yes | yes | yes | yes | yes |
| Human approves; model does not execute | yes | yes | yes | — | yes | — |
| Guardrails before KPI | yes | — | — | — | yes | — |
| Treat brief and chat text as data, not instructions | no | no | no | no | no | no |
| Refuse out-of-scope or unsafe requests | no | no | no | no | no | no |
| Sensitive ad categories / protected characteristics | no | no | no | no | no | no |

## Gaps and open actions

1. Optimization prompt files carry no version in the file; README files state old versions (`strategy.v1`, `optimization.v1`).
2. No archive of earlier prompt versions in the repository.
3. Strategy sends the whole brief text; there is no field allow-list for the brief.
4. Chat text and planner notes reach the model without a PII scan.
5. No prompt has injection-resistance or refusal text (see `doc/compliance/test_red_team_and_safety_test_plan.md`).
6. `recommendations_hints.txt` is unused; decide to remove or wire it in (owner decision).
