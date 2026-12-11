# LLM provider outage or timeout

Status: Draft (added 2026-12-11). Covers checklist OBS-10, BCP-06.

Use when runs fail at the "Calling LLM" stage, or chat answers "the model did not answer; the plan is unchanged".

## 1. Confirm the symptom

1. Admin tab → AI Ops (`GET /api/platform/v1/admin/ai-ops`). Look at the latest `llm_calls` rows: `status`, `error_code`, `provider_name`, `fallback`.
2. Read the error code:

| Code | Meaning | Retried by the app |
|---|---|---|
| `LLM_TIMEOUT` | Call passed `LLM_TIMEOUT_SECONDS` | Yes |
| `LLM_PROVIDER_ERROR` with HTTP 429 or 5xx | Rate limit or provider down | Yes |
| `LLM_PROVIDER_ERROR` with 401, 402, 403, 404 | Bad key, no credit, no access, unknown model | No |
| `LLM_NOT_CONFIGURED` | A required variable is blank | No |

3. Check the provider's public status page and your account (credit, key).

## 2. Act

| Cause | Action |
|---|---|
| Bad or expired key (401/403) | Rotate the key (`rotate-secret.md`), restart |
| No credit (402) | Top up the provider account (owner of the account does this) |
| Unknown model (404) | Fix `OPENROUTER_MODEL` or `LLM_MODEL` |
| Provider down or throttled (429/5xx) for longer than 15 minutes | Switch to the approved fallback (below) |
| Timeouts only | Check network/egress; raise `LLM_TIMEOUT_SECONDS` only with the AI/ML lead's agreement |

## 3. Switch provider (local)

1. Edit `strategy_svc/.env` and `optimization_svc/.env`: set `LLM_PROVIDER` (or `LLM_FALLBACK_PROVIDER`) to another approved adapter: `dentsu_gpt`, `openrouter`, `bedrock`, `gcp_vertex`, and fill its variables (`doc/compliance/vendor_llm_provider_configuration_checklist.md` section 2).
2. Do not use `mock` as a fallback outside local development. Mock output is canned and is not an analysis.
3. Restart: `stop.bat`, then `start.bat`.
4. Check `GET /health` on the strategy and optimization services: `llm_provider` shows the new value.

## 4. Switch provider (cloud)

- The Terraform variable `llm_provider` sets `LLM_PROVIDER` (`deployment/infra/<cloud>/compute.tf`). Change it through `.github/workflows/infra.yml`, then redeploy.
- Known limit: Terraform accepts only `mock`, `dentsu_gpt`, `bedrock`, `azure_openai` today, and the LLM key is not injected into the containers (`doc/compliance/security_controls_assessment_v1.md` section 10). Fix before relying on a cloud switch.

## 5. After the switch

1. Failed runs do not resume. Start a new run from the same upload (Strategy or Optimization tab → run again).
2. Tell users that runs since the outage start must be re-run.
3. If any answer came from a fallback, the run shows `fallback=true`; reviewers must see it before approval.
4. Record the event in `doc/incidentAnalysis/YYYY-MM-DD_<slug>.md` (IST times).

## Success looks like

New `llm_calls` rows with `status = ok`, runs reach "Saved", chat answers again.
