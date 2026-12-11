# LLM provider configuration checklist

Status: Draft (added 2026-12-11)
Checklist items covered: TPR-02, TPR-03, TPR-04, TPR-05, TPR-06
Owner role: AI/ML engineering lead (with the security lead)

## 1. How provider selection works (verified in code)

- `LLM_PROVIDER` picks the adapter; `LLM_FALLBACK_PROVIDER` (default `none`) is tried after the primary fails (`platform_svc/src/platform_svc/common/settings.py:49-50`; `platform_svc/src/platform_svc/llm/core.py` `make_provider`, `call_llm`).
- Adapter names: `mock`, `bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter`.
- Shared limits: `LLM_TIMEOUT_SECONDS` (60), `LLM_MAX_RETRIES` (2), `LLM_MAX_OUTPUT_TOKENS` (8000) (`settings.py:69-71`).
- Retries only for transient errors (timeout, connection failure, HTTP 429, HTTP 5xx). Back-off `min(2 ** attempt, 4)` seconds, i.e. 1 s then 2 s with the default 2 retries (`core.py` `call_llm`). Note: `doc/flowDetails/llm_adapter_failover_flow.md` step 8 says 2, 4, 4 seconds; code differs.
- A fallback answer is labelled `fallback=true` in `llm_calls` and on the run (`platform_svc/src/platform_svc/services/plan_runs.py:193-211`).
- Every call writes an `llm_calls` row with provider, served model, prompt hash, latency and sizes.

## 2. Per-provider checklist

| Check | OpenRouter (`openrouter`) | Dentsu GPT gateway (`dentsu_gpt`) | AWS Bedrock (`bedrock`) | Google Vertex (`gcp_vertex`) | Mock (`mock`) |
|---|---|---|---|---|---|
| Endpoint from env | `OPENROUTER_ENDPOINT` (`llm/openrouter.py:35-36`) | `LLM_BASE_URL` (`llm/dentsu.py`) | boto3 `bedrock-runtime`, `AWS_REGION` (`llm/bedrock.py:22`) | `https://{GCP_LOCATION}-aiplatform.googleapis.com/...` (`llm/gcp.py:48-49`) | In process |
| Model pinning (TPR-04) | `OPENROUTER_MODEL` slug (for example `openai/gpt-4o-mini`); slug is a moving alias unless a dated slug is used. Served slug recorded (`openrouter.py:91`) | Deployment name `LLM_MODEL` + `LLM_API_VERSION` | `LLM_MODEL` model or inference-profile id | `LLM_MODEL` Gemini id | `mock-deterministic` |
| Region / residency | Decided by OpenRouter routing; not set | Gateway owner to confirm | `AWS_REGION` | `GCP_LOCATION` default `us-central1` (`settings.py:74`) — check against client residency | N/A |
| Router restrictions (TPR-02) | **Not set.** Request body has `model`, `messages`, `temperature`, `max_tokens`, optional `response_format` only (`openrouter.py:55-62`). No `provider` object (allowed upstreams, `data_collection: "deny"`, zero-retention preference, fallbacks off) | N/A | N/A | N/A | N/A |
| Retention / no-training (TPR-03) | Account privacy settings: To check and screenshot | To confirm with gateway owner | Bedrock does not use inputs for training per AWS docs; invocation logging setting To check | Vertex data governance / caching setting To check | N/A |
| Auth header | `Authorization: Bearer` from `OPENROUTER_API_KEY` (or `OpenRouter_APIkey`) | `Ocp-Apim-Subscription-Key` from `LLM_API_KEY` | IAM role / AWS credential chain | Service account file or `LLM_API_KEY` token | None |
| Optional headers | `HTTP-Referer`, `X-Title` only when set (`openrouter.py:51-54`) | `x-service-line`, `x-brand`, `x-project` when set | — | — | — |
| 429 handling (TPR-06) | Transient → retry with back-off, then fallback (`openrouter.py:71-72`); tested (`platform_svc/tests/test_openrouter.py:93,125`) | Same pattern (`dentsu.py`) | Throttling → transient (`bedrock.py:43`) | Not verified | No retries |
| Known limits | Per-key rate and credit limits: To record | To record | Account quotas per model and region: To record | Quotas: To record | — |
| User message on limit | Run fails with `LLM_PROVIDER_ERROR` and message "OpenRouter returned HTTP 429"; chat returns 502 "the model did not answer; the plan is unchanged" (`optimization_svc/src/optimization_svc/services/chat.py:48`). No rate-limit-specific UI text | Same | Same | Same | — |
| Terraform support | Not in `llm_provider` validation list | Yes | Yes | Not in list | Yes (dev only by intent) |

Terraform `llm_provider` allows `mock`, `dentsu_gpt`, `bedrock`, `azure_openai` (`deployment/infra/aws/variables.tf:155`; `deployment/infra/gcp/variables.tf:125`). `azure_openai` has no adapter in code.

## 3. Proposed OpenRouter routing settings (TPR-02) — for approval

Add to the request body, driven by env vars (names proposed, not implemented):

| Proposed env var | Request field (OpenRouter `provider` preferences) | Proposed value |
|---|---|---|
| `OPENROUTER_PROVIDER_ONLY` | `provider.only` | Approved upstream list (for example `openai`, `azure`) — to approve |
| `OPENROUTER_DATA_COLLECTION` | `provider.data_collection` | `deny` |
| `OPENROUTER_ZDR` | `provider.zdr` | `true` (zero data retention endpoints only) |
| `OPENROUTER_ALLOW_FALLBACKS` | `provider.allow_fallbacks` | `false` |

Field names must be checked against OpenRouter's current API reference before build (`doc/flowDetails/llm_adapter_failover_flow.md`, "Not verified"). Evidence for TPR-02: a captured request sample (headers removed) showing these fields.

## 4. How to switch provider and re-run evaluation (TPR-05)

1. Choose the target adapter and confirm it is approved for the data (Q-007).
2. Edit `strategy_svc/.env` and `optimization_svc/.env` (local) — set `LLM_PROVIDER` and that adapter's variables (section 2). Do not commit `.env`.
3. Optional: set `LLM_FALLBACK_PROVIDER` to a second approved adapter (never `mock` outside dev).
4. Restart the services (`stop.bat`, `start.bat`). Check `GET /health` on strategy and optimization: `llm_provider` shows the new name (`platform_svc/src/platform_svc/api/http.py:58-62`).
5. Run the evaluation set: the release checklist runner (`releaseChecklist/tools/new_run.py`, `summarize_run.py`) and `optimization_svc/tools/smoke_optimization.py`. Not verified which set is the agreed evaluation.
6. Compare with the previous provider: schema validity, budget check pass rate, `needs_review` rate, latency (`GET /api/platform/v1/admin/ai-ops`).
7. Record below.

Switch test record (blank):

| Date (IST) | From → to | Model | Eval set and result | Fallback tested | Tester |
|---|---|---|---|---|---|
| | | | | | |

## 5. Deprecation tracker (TPR-04, blank)

| Provider | Model in use | Deprecation notice date | Retirement date | Replacement | Migration owner |
|---|---|---|---|---|---|
| | | | | | |

## Gaps and open actions

- TPR-02: no OpenRouter provider restrictions or data-collection deny in the request.
- TPR-03: account retention/training settings not checked; no screenshots.
- TPR-04: model slugs are aliases; no deprecation tracking.
- TPR-05: no switch test recorded; local runs fell back to mock on some calls (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md`).
- TPR-06: provider limits not recorded; no specific user message for rate limits.
- Terraform provider list does not match the code adapters.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| AI/ML engineering lead | | | |
| Security lead (InfoSec) | | | |
| Product owner | | | |
