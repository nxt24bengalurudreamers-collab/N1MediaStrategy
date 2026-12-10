# Flow — LLM adapter selection and failover

Status: **Approved** (D-047, D-048, 2026-12-10). The `openrouter` adapter is **Implemented**. The other adapters are **Implemented** in `platform_svc/src/platform_svc/llm/`. Diagram: `doc/flowDetails/llm_adapter_failover_flow.drawio`. Contract: `doc/architecture/12_v1_demo_build_spec.md` section 10. Variables: `doc/architecture/06_config_env_vars.md` section 3.

## Scope

The step inside a run's `calling_llm` stage (strategy and optimization) and inside each chat turn. It chooses the adapter from configuration, calls it, retries transient failures, uses one fallback when one is set, and records the call. Prompt building and JSON parsing are in `strategy_run_flow.md` and `optimization_run_flow.md`.

## Trigger

A run reaches `calling_llm`, or a chat turn needs an answer. Runs call the provider inside the background worker. Chat is synchronous.

## Steps

| # | Action | Reads | Writes | Gate or exit |
|---|---|---|---|---|
| 1 | Read `LLM_PROVIDER` and `LLM_FALLBACK_PROVIDER` | container `.env` (settings) | — | Name not in the provider list: refuse start-up (Planned). Today the error is raised at call time |
| 2 | Check `mock` against `APP_ENV` | `APP_ENV` | — | `mock` as primary or fallback in `prod`: refuse start-up (Planned; D-013) |
| 3 | Select the adapter | provider name | — | `bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter` or `mock` |
| 4 | Call the provider | `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_OUTPUT_TOKENS`, adapter settings | external HTTP call; `mock` answers in-process | Timeout: transient error |
| 5 | Answer received? | provider response | — | No: step 6 |
| 6 | Log the attempt failure | error code, provider, attempt number | one JSON log line (no key, no prompt text) | — |
| 7 | Transient error? | error code (table below) | — | Yes: step 8. No: step 9 |
| 8 | Retries left? | `LLM_MAX_RETRIES` | — | Yes: back-off of 2, 4, then 4 seconds, then step 4. No: step 9 |
| 9 | Fallback set and not tried? | `LLM_FALLBACK_PROVIDER` | — | Yes: step 10. No: step 11 |
| 10 | Use the fallback adapter | `LLM_FALLBACK_PROVIDER` | — | Back to step 3. Any result from it is labelled `fallback=true` |
| 11 | Write the failure row | error code, provider, model, latency | `platform.llm_calls` (status `error`, `error_code`); no prompt text in the row | Run `failed` at `calling_llm`; chat returns `502`; plan unchanged |
| 12 | Return the result | answer text, usage, latency | — | Continue to step 13 |
| 13 | Write the success row | provider, model, latency, input and output sizes | `platform.llm_calls` (status `ok`, or `fallback` when step 10 answered); prompt and raw answer files under `<env>/<service>/output/<run_id>/llm/` | The caller parses the JSON (run flow, step 6) |

## Error codes

| Code | Raised when | Transient | Retried | Run result |
|---|---|---|---|---|
| `LLM_TIMEOUT` | The call passes `LLM_TIMEOUT_SECONDS` | Yes | Yes | Run `failed`; chat `502` |
| `LLM_PROVIDER_ERROR` | HTTP 429 or 5xx, or a connection failure (transient). HTTP 401, 402, 403, 404, other 4xx, or an answer with no content (not transient) | As stated | 429, 5xx and connection failures only | Run `failed`; chat `502` |
| `LLM_NOT_CONFIGURED` | A required setting is blank (for example `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`; `LLM_API_VERSION` for `dentsu_gpt`) | No | No | Run `failed`; chat `502` |

`LLM_INVALID_OUTPUT` is not raised here. The caller raises it after the JSON check (run flow, step 6).

## Decision gates

Diamonds in the diagram: steps 2, 5, 7, 8, 9 and the start-up check in step 1. Every gate has a Yes and a No edge.

## Persistence and files

- `platform.llm_calls`: one row per call, with provider, model, status, error code, latency and sizes. The row holds no prompt text. Prompt hash and file paths are kept as in the table specification (12 section 12).
- Files: prompt and raw answer under the run's `llm/` folder (local folder or S3 prefix, per `OBJECT_STORE_BASE_URI`).
- Logs: one JSON line per failed attempt. Keys and prompt text never reach the log.

## Background and timing

- Each attempt has the timeout `LLM_TIMEOUT_SECONDS`. The back-off waits run on the same worker thread, so they add at most a few seconds per retry.
- A process restart during the call leaves the run `running`. The next start marks it `failed` with `INTERRUPTED` (12 section 16).

## Adapter notes

- `bedrock`: Converse API through boto3. Region from `AWS_REGION`. Section 10.1.
- `dentsu_gpt`: deployment path with `api-version`. Section 10.2.
- `gcp_vertex`: Gemini `generateContent`. Section 16.
- `openrouter`: OpenAI-compatible chat completions. Section 10.2a. No `response_format` is sent. The adapter returns the answering model slug.
- `mock`: deterministic and in-process. It never calls out, and it makes no retries.

## Not verified

- No live call has been made to any provider in V1. The demo runs on `mock`.
- The OpenRouter request fields, the model slugs and the provider data-retention preference must be checked against OpenRouter's current API reference before the adapter is built.

## Open items

- Q-056 and Q-060: the demo primary and the model slugs.
- Q-061: data-processing approval for OpenRouter (gate G-B) before any client data is sent.
- Start-up checks in steps 1 and 2 are Planned. Today an unknown name fails at call time.
