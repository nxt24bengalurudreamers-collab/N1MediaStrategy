# 05 — AI Agent and LLM Layer

Status: **Proposal for Gate A.** The AI design is being brainstormed in parallel (I-12). Treat prompts and agent roles as drafts until the product owner accepts them. Flow: `doc/flowDetails/strategy_run_flow.drawio` and `optimization_run_flow.drawio`.

## 1. Principles

1. **Deterministic numbers, generative language.** Calculations (spend, pacing, KPI index, allocation arithmetic, budget checks) are computed in code. The LLM explains, structures and proposes within limits. It never does arithmetic that the code can do.
2. **Grounded or labelled.** Every number in an output is either traceable to an observed row or a labelled assumption. Anything else is rejected by a grounding check.
3. **Four layers always.** Observed, analysed, proposed, justified (see `governance/14_...`).
4. **Bounded autonomy.** Agents propose. They never apply, send or publish. Approval is a separate state.
5. **Structured outputs.** Every LLM call returns JSON validated against a schema. Invalid output is retried once, then the run is flagged `needs_review`.
6. **Versioned prompts.** Each prompt has an id and version (`prompt_id`, `prompt_version`). Every trace records both.

## 2. Agent roles (V1)

Agents are logical roles implemented as functions with one LLM call each (or none). Keeping them few makes them testable.

| Agent role | Container | Input | Output (schema) | LLM call? |
|---|---|---|---|---|
| Brief extractor | strategy_svc | IO workbook parsed rows, optional brief text | `BriefExtraction` (objective, primary KPI, budget, currency, flight, markets, guardrails, constraints) | Yes (text only); IO parsing is code |
| Availability checker | strategy_svc | Market, channel catalogue (env or config table) | `ChannelAvailability` | No (rules) |
| Costing engine | strategy_svc | Rate assumptions (config), budget per channel | `ChannelCosting` (impressions, clicks, conversions, CPA; formula-driven) | No |
| Mix proposer | strategy_svc | Brief, availability, costing, playbook rules | `MixProposal` (roles, shares, flighting, rationale per channel) | Yes |
| Constraint checker | common/guardrails | MixProposal, brief | `ConstraintReport` (pass or fail per rule) | No |
| Pacing and KPI analyst | optimization_svc | Daily performance, IO targets | `PacingSnapshot` rows | No |
| Quadrant classifier | optimization_svc | PacingSnapshot | Quadrant per line item per day | No |
| Driver diagnoser | optimization_svc | Quadrant, KPI decomposition (CPM, CTR, CVR), change history | `Diagnosis` (drivers with evidence) | Yes (for narrative); numbers are code |
| Action drafter | optimization_svc | Diagnosis, guardrails, approval matrix | `OptimizationAction` drafts with projected effect (labelled) | Yes |
| Optimization strategy composer | optimization_svc | Insights and KPIs set (quadrants, pacing, KPI index, drivers) | Optimization strategy JSON: ordered actions, each with observed evidence and projected effect kept separate | Yes (Flow 2 on the whiteboard) |
| Plan writer (Excel) | strategy_svc, optimization_svc | Approved proposal JSON | Excel export: Plan, Channels, Flighting, Assumptions, Trace summary (strategy); Insights, Actions, Evidence, Assumptions (optimization) | No (code) |
| Explainer | platform_svc | Any output with its trace | Plain-language summary (four layers) | Yes (optional; can be template in V1) |

## 3. Prompt registry (V1 minimum)

| prompt_id | Used by | Purpose |
|---|---|---|
| `brief_extract` | Brief extractor | Extract brief fields from text into `BriefExtraction` |
| `mix_propose` | Mix proposer | Propose channel roles and shares within budget |
| `diagnose_driver` | Driver diagnoser | Narrate the driver tree with evidence references |
| `draft_action` | Action drafter | Draft actions with projected effect and risks |
| `explain_layers` | Explainer | Plain-language version of the four layers |

Prompts are text files in each container under `prompts/`, loaded by id and version from env-configured paths. Changing a prompt version needs no code change. Prompts never contain raw personal data (see `12_...`).

## 4. Model and provider configuration

All selection is by environment variable:

| Variable | Example | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `bedrock` / `dentsu_gpt` / `gcp_vertex` / `openrouter` / `mock` | Which adapter to use. These are the V1 adapters; `azure_openai` is not built in V1 |
| `LLM_MODEL` | `<model id from provider>` | Model name |
| `LLM_BASE_URL` | `<endpoint>` | Provider endpoint |
| `LLM_API_KEY_REF` | secret name | Name of the secret holding the key (never the key) |
| `LLM_TIMEOUT_SECONDS` | `60` | Per call |
| `LLM_MAX_RETRIES` | `2` | Retries on transient errors |
| `LLM_MAX_OUTPUT_TOKENS` | `2000` | Output cap |
| `LLM_COST_PER_1K_INPUT`, `LLM_COST_PER_1K_OUTPUT` | `0.0` | For cost tracking |
| `RUN_COST_CAP_USD` | `1.00` | Run stops and flags `cost_cap_reached` above this |
| `LLM_MOCK_MODE` | `true` | Deterministic mock responses for tests and demos without a provider |

The `mock` provider lets the whole flow run during the hackathon even if no provider is approved yet. Note the **Dentsu** name is canonical for the Dentsu GPT-compatible API.

`openrouter` (I-48) is one more adapter, not a wrapper around the others. It uses the OpenAI-compatible chat completions request, with one OpenRouter key and a `<vendor>/<model>` slug in `LLM_MODEL`. Each container chooses its adapter by `LLM_PROVIDER`. Adapter selection, retries and fallback are drawn in `flowDetails/llm_adapter_failover_flow.drawio`.

## 5. Adapter contract

- Input: `LlmRequest { prompt_id, prompt_version, messages, response_schema, max_output_tokens, metadata{trace_id, run_id, container} }`
- Output: `LlmResponse { content_json, model, provider, usage{input_tokens, output_tokens}, latency_ms, cost_estimate, status }`
- Errors: `LLM_TIMEOUT`, `LLM_RATE_LIMITED`, `LLM_INVALID_OUTPUT`, `LLM_PROVIDER_ERROR`, `LLM_COST_CAP`. Each is logged in `platform.llm_calls`.
- Provider-specific payload translation sits inside the adapter. Callers never see it.
- Every adapter implements the same two calls: `complete(settings, system, user_text)`, returning `(text, usage)`, and `model_for(settings)`. A new adapter is one module under `platform_svc/llm/` plus one entry in the provider list and the selector. Callers do not change.

## 6. Grounding and validation

1. **Schema check:** output must match its JSON schema.
2. **Numeric grounding:** every numeric value in a proposal must match a value in the observed or analysed layer, or be listed as an assumption with a source. Mismatches are flagged `ungrounded_number`.
3. **Budget check:** sum of allocations must equal the budget within rounding, and no channel may breach its minimum or maximum (`G-01`, `G-02`).
4. **Guardrail check:** viewability, IVT, brand-unsafe, frequency and pacing thresholds are evaluated in code. Breaches are surfaced, never hidden by a good KPI.
5. **Prompt-injection check:** uploaded text (brief, notes) is treated as data. Instructions inside it are not executed. Fields are extracted with a schema, and free text is quoted in the trace.

## 7. Failure behaviour

| Failure | Behaviour |
|---|---|
| Invalid JSON after retry | Run status `needs_review`; show raw output in trace; no proposal created |
| Budget check fails | Proposal blocked; `budget_exceeded` shown; alternatives offered if computed |
| Provider down | Adapter returns `LLM_PROVIDER_ERROR`; run `failed` with retry button; no partial proposal |
| Cost cap reached | Run stops; partial trace kept; flagged |
| Mock mode on in a non-dev environment | Startup refuses (config check) |

## 8. What the LLM must never do

- Apply or publish any change.
- Invent a number, a rate, a benchmark, a client fact or a past result.
- Read or output direct identifiers from uploaded data.
- Override a guardrail or approval rule.

## 9. Whiteboard flows and learning memory

- **Flow 1 (strategy):** brief → extract → LLM → strategy JSON → HITL chat and refine → final plan (Excel). The whiteboard also shows a loop from the extracted info back into the LLM. Its meaning is unclear (Q-041). V1 treats it as "re-run with refined inputs", not as learning.
- **Flow 2 (optimization):** analytics output → insights and KPIs → LLM → optimization strategy JSON → HITL chat and refine → optimization plan to ad platforms.
- **Learning DB and memory:** the whiteboard shows the final plan feeding a learning DB, which feeds the LLM. This is the V2 "memory of historical runs" item (D-022). In V1 the schema reserves no table for it; the trace and the approval history are the only history the LLM sees.
