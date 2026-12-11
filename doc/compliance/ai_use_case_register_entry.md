# AI use case register entry: Media Strategy & Optimization Engine (V1)

Status: Draft (added 2026-12-11)
Checklist items covered: AIG-01 (supports AIG-03, AIG-04)
Owner role: AI governance lead (entry); product owner (content)

This is the proposed entry for the enterprise AI inventory. Nothing here is approved. The inventory system itself is not part of this repository.

## 1. Identity

| Field | Value | Evidence |
|---|---|---|
| Use case name | Media Strategy & Optimization Engine | `doc/01_product_vision_and_scope.md` |
| Version in scope | V1 hackathon demo (challenge CH031) | `doc/00_project_instructions_log.md` I-28, I-33, I-38 |
| Use cases | UC-1 Strategy: refine a client media brief into a 3x3 insertion-order matrix and line items. UC-2 Optimization: analyse an in-flight DV360 campaign and propose a new split of the remaining budget | `doc/data/strategy_brief_refinement_v1.md`, `doc/data/optimization_v1_pipeline.md` |
| Status of data | Synthetic data only (CH031 pack, synthetic memory tables). No real client data yet | `strategy_svc/data/historical_memory_v1.xlsx` sheet `about`; `optimization_svc/data/optimization_memory_seed_v1.csv` (`source = synthetic_seed`, 50 rows) |
| Demo tenants | Nike, Target (logical isolation by `environment_id`) | `platform_svc/config/environments.json`; decision D-030 |
| Deployment | Local demo; cloud design for AWS or GCP (Terraform in `deployment/infra/`) | `doc/deployment/`; `deployment/infra/aws`, `deployment/infra/gcp` |

## 2. Purpose and users

| Field | Value |
|---|---|
| Business purpose | Help agency planners produce and adjust media plans faster, with a traceable reason for every number |
| Intended users | Agency media planners (role `end_user`), agency admins and consultants (role `admin`) |
| Affected parties | Advertiser clients (their budgets and plans); no consumers are profiled |
| Decision type | Recommendation only. A human approves; people apply changes in DV360 outside the tool |
| Out of scope | Writing to any live media platform; targeting of individuals; processing personal data; automatic approval |

## 3. Risk tier (proposed)

| Framework | Proposed tier | Basis |
|---|---|---|
| Internal AI risk tier | **Medium** (proposed) | Advisory output that moves client money after human approval; synthetic data today; real client data later (Q-061) |
| EU AI Act | Limited or minimal risk, not high-risk (draft) | `doc/compliance/legal_ai_act_classification_memo.md` |
| Re-assess when | Real client data is used; a new use case is added; output is applied automatically; the model or provider changes | — |

## 4. Owners (names to be filled)

| Role | Name | Date |
|---|---|---|
| Business owner | | |
| Technical owner | | |
| Model and prompt owner | | |
| Data owner (per client) | | |
| AI governance reviewer | | |

## 5. Models and providers

| Item | Value | Evidence |
|---|---|---|
| Adapter selection | `LLM_PROVIDER`, optional `LLM_FALLBACK_PROVIDER`, per container | `platform_svc/src/platform_svc/common/settings.py:49-53`; `platform_svc/src/platform_svc/llm/core.py:18,49-65` |
| Adapters in code | `openrouter`, `dentsu_gpt` (Dentsu GPT-compatible gateway), `bedrock`, `gcp_vertex`, `mock` | `platform_svc/src/platform_svc/llm/` |
| Demo route | OpenRouter, model `openai/gpt-4o-mini` (from `.env.example`) | `strategy_svc/.env.example`, `optimization_svc/.env.example`; decision D-058 |
| Fallback in demo | `LLM_FALLBACK_PROVIDER=none` in the examples; `mock` is for tests | same files |
| Settings | Temperature 0 (hard-coded in each adapter); max output tokens `LLM_MAX_OUTPUT_TOKENS` | `platform_svc/src/platform_svc/llm/openrouter.py:58`, `dentsu.py:37`, `bedrock.py:36`, `gcp.py:60` |
| Prompts | 6 prompt files, versions `strategy.v2` and `optimization.v4` | `doc/compliance/ai_prompt_inventory.md` |
| Domain SLM | Designed, built, not run; not in the serving path | `doc/architecture/18_domain_slm_finetuning_v1.md` |

## 6. Data used

| Data | Goes to the model? | Control |
|---|---|---|
| Media brief workbook (all cells) | Yes, as cell-addressed text | PII scan blocks direct identifiers before storage (`platform_svc/src/platform_svc/api/routes_platform.py:129-153`) |
| DV360 delivery files (creative, device, geography) | Aggregated pivots only | `optimization_svc/src/optimization_svc/services/payload.py:24-62` |
| Playbook (`.pptx`) | Yes, whole text | `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx` |
| Historical memory | Yes, rows of the same domain | Seed rows are fictional; pipeline rows only for the caller's environment (`optimization_svc/src/optimization_svc/services/memory.py:73-74`) |
| Personal data | Not intended | Upload scan, prompt rule "no personal data" |

## 7. Human oversight

| Control | Evidence |
|---|---|
| Approval recorded in `approvals` with approver, time, plan version and plan hash | `platform_svc/src/platform_svc/services/plan_runs.py:458-489` |
| Export only after approval | `plan_runs.py:505-510` (`APPROVAL_REQUIRED`) |
| Review and approval chat to challenge or redirect | `plan_runs.py:391-437` |
| No write-back to DV360 | No platform client in code; Excel note `optimization_svc/src/optimization_svc/export/excel.py:166` |

## 8. Links

- Impact assessment: `doc/compliance/ai_impact_assessment.md`
- Guardrails evidence: `doc/compliance/ai_guardrails_evidence.md`
- Prompt inventory: `doc/compliance/ai_prompt_inventory.md`
- Evaluation protocol: `doc/compliance/test_ai_evaluation_protocol.md`

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Business owner | | | |
| Technical owner | | | |
| AI governance | | | |

## Gaps and open actions

1. Owner names are blank; the entry is not in the enterprise inventory yet.
2. Risk tier is a proposal; AI governance must confirm it.
3. No model or system card exists (AIG-03). This entry is not a substitute.
4. Temperature is fixed in code, not set by an environment variable.
5. No approved model list exists; any model slug in `.env` is accepted.
