# LLM cost model, caps and tagging

Status: Draft (added 2026-12-11)
Checklist items covered: OBS-12, OBS-13, OBS-14 (supports SEC-18)
Owner role: Product owner (budget); engineering lead (method)

## 1. What is recorded today

| Item | Status | Evidence |
|---|---|---|
| Characters in and out per call | Recorded | `llm_calls.input_chars`, `output_chars` (`platform_svc/src/platform_svc/services/plan_runs.py:208`) |
| Tenant, run, purpose, provider, model per call | Recorded | `llm_calls.environment_id`, `run_id`, `purpose`, `provider_name`, `model` |
| Tokens | Not stored | The OpenRouter adapter reads `usage.prompt_tokens` and `completion_tokens` (`platform_svc/src/platform_svc/llm/openrouter.py:87-92`) but `record_llm` drops them |
| Cost | Not stored | No price table or cost column |
| Output token ceiling | Configured | `LLM_MAX_OUTPUT_TOKENS` (8000 in `optimization_svc/.env.example`, 16000 in `strategy_svc/.env.example`) |
| Other abuse limits | Partial | Chat message 2,000 characters (`platform_svc/src/platform_svc/models/requests.py:13-14`); upload `MAX_UPLOAD_MB` 25; login lockout `LOGIN_MAX_FAILURES`. No per-user or per-tenant run or token limit |

## 2. Estimation method

1. Tokens ≈ characters / 4. **Assumption**: a rule of thumb for English text; JSON, numbers and cell addresses may tokenize differently. Replace with stored token counts once they are recorded.
2. Cost per call = input tokens x input price + output tokens x output price.
3. Prices used, for `openai/gpt-4o-mini`: USD 0.15 per million input tokens and USD 0.60 per million output tokens. **Public list price, to verify** on the OpenRouter model page and invoice before use; OpenRouter fees and currency conversion not included.
4. A repair retry is a second full call: the worst case doubles a call's cost.

## 3. Estimates from demo calls (OpenRouter, 2026-12-11)

Character counts from a read-only query of `localOnly/control.db` (`llm_calls`, provider `openrouter`). Synthetic DS01 data.

| Unit | Input chars | Output chars | Input tokens (≈) | Output tokens (≈) | Cost USD (≈, to verify) |
|---|---|---|---|---|---|
| Strategy run, generation only (plan, line items, 2 brief-change calls) | 160,224 | 34,186 | 40,100 | 8,500 | 0.011 |
| Strategy chat turn | 82,601 | 11,035 | 20,700 | 2,800 | 0.005 |
| Strategy run with one chat turn (measured run, 5 calls) | 242,825 | 45,221 | 60,700 | 11,300 | 0.016 |
| Optimization run (1 plan call; average of 2 runs) | 92,549 | 6,483 | 23,100 | 1,600 | 0.004 |

Main cost driver: the whole playbook and brief text go into every strategy call, including chat (`doc/compliance/ai_prompt_inventory.md`).

Illustrative month (not a forecast): 100 strategy runs and 200 optimization runs, 3 chat turns each, about USD 6 to 7 in model cost at the prices above.

## 4. Proposed caps (names only; not implemented)

| Variable (proposed) | Meaning | Suggested start value |
|---|---|---|
| `LLM_PRICE_INPUT_USD_PER_MTOK` | Input price used to compute cost | from provider page |
| `LLM_PRICE_OUTPUT_USD_PER_MTOK` | Output price used to compute cost | from provider page |
| `RUN_MAX_LLM_TOKENS` | Token limit per run (all calls incl. repairs); stop the run with a clear error when reached | 150,000 |
| `RUN_COST_CAP_USD` | Cost limit per run (name already used in `doc/governance/14_traceability_explainability_observability.md` s.6) | 0.10 |
| `LLM_MAX_CALLS_PER_RUN` | Calls per run including chat | 30 |
| `TENANT_DAILY_COST_CAP_USD` | Daily spend limit per environment; new runs refused above it | 5.00 |
| `TENANT_DAILY_RUN_LIMIT` | Runs per environment per day | 100 |
| `USER_HOURLY_RUN_LIMIT` | Runs per user per hour (denial-of-wallet, SEC-18) | 20 |
| `COST_ALERT_THRESHOLD_PCT` | Alert when a tenant reaches this share of its daily cap | 80 |

Values are proposals for the product owner; they are not in any `.env.example`.

## 5. Tagging scheme

| Level | Today | Proposed |
|---|---|---|
| Cloud resources (AWS `default_tags`, GCP `default_labels`) | `project`, `environment`, `managed_by` (`deployment/infra/aws/versions.tf:22-27`, `deployment/infra/gcp/versions.tf:24-28`) | add `service`, `owner`, `cost_centre`, `data_class` |
| Tenant | not a resource tag (infrastructure is shared; isolation is logical, D-030) | attribute cost per tenant from `llm_calls.environment_id`; a dedicated tenant stack would add a `tenant` tag |
| LLM calls | `environment_id`, `run_id`, `purpose`, `provider_name`, `model` | add `input_tokens`, `output_tokens`, `cost_usd`, `region` |
| OpenRouter requests | optional `OPENROUTER_APP_TITLE`, `OPENROUTER_SITE_URL` headers | Not verified whether per-tenant attribution is possible on the provider side |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Product owner (budget) | | | |
| Engineering lead | | | |

## Gaps and open actions

1. Store tokens and cost per call (small change in `record_llm`).
2. Verify prices from the provider and the first invoice.
3. Implement and test the caps; none exist today (OBS-13, SEC-18).
4. Cloud cost per tenant and per service is not tracked (no deployed environment yet).
5. Reduce prompt size (playbook sent whole in every strategy call) if cost matters.
