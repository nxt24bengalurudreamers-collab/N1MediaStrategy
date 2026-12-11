# Model card: Optimization (UC-2, V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: AIG-03 (support), DOC-10 (support), EXP-01 (support)
Owner role: Optimization developer (facts), product owner (intended use and limits)

This card describes an AI **use** (an LLM behind code calculations and checks), not a model the team trained. Sources: `optimization_svc/README.md`, `optimization_svc/src/optimization_svc/services/pipeline.py`, `services/proposal.py`, `services/payload.py`, `services/chat.py`, `optimization_svc/prompts/`, `doc/data/optimization_v1_pipeline.md`, `doc/governance/19_optimization_v1_controls.md`.

## 1. Intended use

- Mid-flight review of a running **programmatic (DV360)** campaign at a checkpoint. A planner selects a campaign folder; code computes the analysis to date; the model gives a verdict (very necessary / can optimize / no need), 5 to 10 lines of reasoning and a new remaining budget per line item (plus optional settings changes).
- The planner reviews, challenges in chat and approves. Approval produces an Excel "optimized strategy" file and adds one row to the optimization memory. **People make any DV360 change by hand; the engine never writes to it.**
- Users: planners (`end_user`) and Dentsu admins in the active client environment.

## 2. Out-of-scope uses

- Real client data in V1 (synthetic DS01 to DS30 only).
- Search and social optimization; new line items (`new_line_items_allowed: false` in the payload).
- Changing spend to date or the total budget.
- Brand safety and IVT evaluation (verification files are not read in V1; see section 7).
- Automatic or scheduled execution, or any action without human approval.

## 3. Inputs

| Input | Source |
|---|---|
| Campaign folder: one `*Media_Brief*.xlsx`, SDF insertion orders and line items CSVs, creative, device and geography CSVs | `CAMPAIGN_FOLDERS_ROOT` on the server; selected by the planner |
| Analysis to date (pacing, KPI index to date and trailing 3 days, guardrails, code signal) | Computed by code (`analytics/pacing.py`, `analytics/kpis.py`, `analytics/pivots.py`) |
| Playbook | `OPTIMIZATION_PLAYBOOK_FILE`, cut to `OPTIMIZATION_PLAYBOOK_MAX_CHARS` (60,000) |
| Historical memory | `optimization_memory` table: 50 synthetic seed rows plus rows from approvals in the same environment; up to `OPTIMIZATION_MEMORY_MAX_ROWS` (8), same domain |
| Chat message | Planner, max 2,000 characters; not PII-scanned |

## 4. Outputs

- Plan document `optimization.v1` per version: campaign, budget, analysis to date, dimension pivots and highlights, analysis summary, verdict, reasoning (playbook and memory references, assumptions, confidence, risks, what would change the answer), proposal (new remaining per line item, stage split, dimension actions), memory used, guardrails, projections, four layers, validation (`doc/data/data_dictionary_v1.md` section 4).
- Chat reply with four layers; optionally a new version (audited `plan_regenerated`).
- After approval: `optimization_final_plan_<run_id>.xlsx` (brief-layout sheets with new full-flight budgets; analysis; pivots; reasoning; Four Layers; Sources & Warnings; approval record with the note that the engine never writes to DV360) from `optimization_svc/src/optimization_svc/export/excel.py`, and one `optimization_memory` row (`memory_row_added`).

## 5. Prompts and versions

| Prompt | Purpose | Version |
|---|---|---|
| `optimization_svc/prompts/optimization_plan.md` | Verdict, reasoning, new allocation | `optimization.v3` |
| `optimization_svc/prompts/optimization_chat.md` | Chat answer or new body | `optimization.v3` |

`PROMPT_VERSION = "optimization.v3"` in `services/proposal.py`. `prompts/recommendations_hints.txt` is not referenced by any code (unused). Each call stores the prompt version and a SHA-256 of the prompt in `llm_calls`.

## 6. Providers

Same adapter layer as Strategy (`platform_svc/src/platform_svc/llm/core.py`): `mock`, `openrouter`, `dentsu_gpt` (Dentsu GPT-compatible gateway), `bedrock`, `gcp_vertex`; `LLM_PROVIDER` and `LLM_FALLBACK_PROVIDER` in `optimization_svc/.env`. Local demo on 2026-12-11: OpenRouter `openai/gpt-4o-mini` with mock fallback (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md`). Fallback answers are stored with `fallback = true`.

## 7. Guardrails (in code)

| Guardrail | Where | Effect |
|---|---|---|
| All arithmetic in code (pivots, pacing, KPI index, totals) | `analytics/` | The model never computes reported numbers |
| Output contract: verdict level, headline, 5 to 10 reasoning lines, every line item with a budget >= 0, only known line items | `proposal.py` contract checks, one repair | Still wrong: `needs_review`, `LLM_INVALID_OUTPUT` |
| New allocations add exactly to the remaining budget; spend to date fixed; IO lines add up; no negative line | `proposal.py` checks; code reconciles small gaps with a warning | `BUDGET_EXCEEDED`, version invalid |
| Verdict consistent with the proposal; a line failing viewability must be cut or get a settings change | `proposal.py` | Contract error, repair |
| Step size above `MAX_STEP_SIZE_PCT` (20%) | `proposal.py` | **Warning only**, not blocked |
| Model verdict differs from the code signal | `proposal.py` | Warning; UI says "differs from the model: read the reasoning" |
| Citations: unknown memory ids, no memory, no playbook rule | `proposal.py` | Warnings |
| Viewability guardrail from the brief | `analytics/pacing.py` | Pass / fail per line, shown in the Guardrails section |
| Brand safety, IVT | Not evaluated in V1 | Shown only if present in the brief guardrails; no data source |
| PII: flagged CSVs excluded from the run | `api/routes.py` select, `ingest/campaign_folder.py` | Listed in `excluded_files_json` and the audit event. The brief xlsx is not scanned |
| Human approval of the exact version | `platform_svc/.../plan_runs.py` | `approvals` row with `plan_sha256` |

## 8. Evaluation status

- Tests: `optimization_svc/tests/` (33 tests across campaign folder, pivots and analysis, proposal and memory, API), plus `tests/test_v1_e2e.py`. Mock provider.
- `doc/data/optimization_v1_pipeline.md` section 12 records a verification on 2026-12-11.
- **Not done:** evaluation set with a real model, faithfulness spot checks, red-team tests, regression gate on prompt or model change.

## 9. Known limits

- Synthetic data; folder read from the server, not uploaded.
- Single dimension pivots only (no geo x device); top values per dimension in the model view.
- KPI definitions for CTC, CTI and CTR are assumptions in `config/pivot_kpis_v1.json`.
- Memory is matched by domain, not by similarity; approved runs feed memory without an outcome back-fill.
- No token or cost tracking.

## Gaps and open actions

1. Decide if the step-size guideline should block (AIG-10). Owner: product owner.
2. Brand safety and IVT data source for Pilot (MED-03). Owner: product owner.
3. Scan the brief xlsx in the campaign folder too. Owner: optimization developer.
4. Remove or document `prompts/recommendations_hints.txt` (edit not made: add-only round).
5. Evaluation and red-team sets (TST-10, TST-13).
