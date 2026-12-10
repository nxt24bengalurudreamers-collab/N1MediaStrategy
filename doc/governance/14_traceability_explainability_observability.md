# 14 — Traceability, Explainability, Auditability and Observability

Status: **Proposal for Gate A.** Requirement I-17 and I-18: every AI output is layered into four parts. Covers AI ops analytics. Diagram: the flows in `doc/flowDetails/`.

## 1. The four-layer reasoning record

Every AI output (a plan, a diagnosis, an action, an explanation) is built from four layers. The layers are stored as ordered rows in `platform.reasoning_traces` and shown in that order in the UI.

| Layer | Question it answers | Contains | Example (UC-2) | Must include |
|---|---|---|---|---|
| **1. Observed** | What did it see? | Data facts with references: dataset version, file, line item, dates, raw values | "Line item GGF_IN_RX_Prospecting_Display_InMarket: spend INR 412,000 over 7 days; pacing 61%; vCPM 168 (target 141)." | Source reference for every value |
| **2. Analysed** | What did it work out? | Calculations and comparisons: pacing %, KPI index, quadrant, driver tree, trend | "KPI index = 141 ÷ 168 = 0.84 (lower is better). Quadrant Q4 (pacing < 90%, performance < 0.95)." | Formula and inputs; no new facts |
| **3. Proposed** | What does it recommend? | Action, amount, from → to, scope, constraints respected | "Reallocate INR 320,000 from display in-market to CTV premium (Q1)." | Constraints checked (G-01, G-02, G-10 …) |
| **4. Justified (why)** | Why this proposal? | Reasoning chain linking 1–3, labelled assumptions, confidence, risks, what would change the answer, alternatives considered | "Display delivers below pace and below KPI; CTV is on pace and above KPI; moving INR 320,000 keeps display at 2× the minimum spend. Confidence 0.62 (low volume). Would change if display vCPM falls below 141 for 3 days." | Assumptions labelled; risks; confidence |

Rules:

1. Layers are written in order and cannot be skipped (G-08).
2. Numbers in layers 2 to 4 must be traceable to layer 1 or to a labelled assumption (G-15).
3. Projected outcomes appear only in layer 3 and 4, labelled `projected` (G-16).
4. The explanation shown to the user is generated from the layers, not written separately, so the explanation and the trace cannot drift.
5. Each layer item has a stable `item_key` so pushbacks can target it.

## 2. Trace data model (summary)

| Table | Role |
|---|---|
| `platform.reasoning_traces` | One row per item: `trace_id`, `run_type`, `run_id`, `layer`, `seq`, `item_key`, `content`, `evidence_refs`, `is_assumption` |
| `platform.llm_calls` | One row per model call: prompt id and version, provider, model, tokens, latency, cost, status |
| `platform.audit_events` | One row per state change or user action |
| `platform.pushbacks` | Challenges to a layer item |

Trace id is created with the run and returned to the caller (`trace_id` in run responses and `X-Trace-Id` header).

## 3. Explainability features (V1)

| Feature | Description |
|---|---|
| Layer viewer | Four tabs or stacked panels on each output, with evidence links |
| Evidence links | Click a value to see the source row, file and date |
| Assumption list | Every assumption with its source (brief, default, model) and a "challenge" button |
| Confidence | Shown as a band with the reason (volume, data quality, tracking health) |
| Plain-language summary | Template-based in V1; LLM explainer optional (`05_...`) |
| What would change the answer | Listed in layer 4 |
| Comparison with the baseline | Engine output compared with a simple rule baseline (for example: "keep current budget split"). Required by the challenge's evaluation framing |

## 4. Auditability

| Requirement | Implementation |
|---|---|
| Who did what, when | `audit_events` with `actor_type`, `actor_id`, `occurred_at` |
| What changed | `before` and `after` JSON |
| Why | `reason_code` and `comment` on pushbacks and approvals |
| Cannot be altered | Application role has INSERT and SELECT only on `audit_events`; nightly hash chain (`prev_hash`, `row_hash`) added in Phase 2 if time permits (V1: documented, not enforced) |
| Replay | Given a `trace_id`, the dataset version, parameters, prompt versions and model are known, so a run can be re-executed for comparison |
| Retention | As `12_...` section 6 |

Audit event naming: `<entity>.<verb>` in past tense, for example `dataset_version.validated`, `strategy_run.succeeded`, `optimization_action.proposed`, `approval.approved`, `guardrail_policy.updated`.

## 5. Observability

### 5.1 Logs

- Structured JSON, one line per event. Fields: `ts` (IST and UTC), `level`, `service`, `env`, `request_id`, `trace_id`, `run_id`, `user_role` (not user email in logs), `event`, `duration_ms`, `error_code`.
- Never log prompts, responses, raw rows, secrets or personal data.

### 5.2 Metrics

| Metric | Type | Labels | Use |
|---|---|---|---|
| `http_requests_total` | counter | service, route, status | Health |
| `http_request_duration_seconds` | histogram | service, route | Latency |
| `run_duration_seconds` | histogram | run_type, status | Performance |
| `llm_calls_total` | counter | provider, model, prompt_id, status | AI ops |
| `llm_latency_seconds` | histogram | provider, model | AI ops |
| `llm_tokens_total` | counter | provider, model, direction | Cost |
| `llm_cost_usd_total` | counter | provider, model | Cost |
| `guardrail_hits_total` | counter | code, severity | Quality |
| `approvals_pending` | gauge | approver_role | Process |
| `pushbacks_total` | counter | layer, reason_code | Quality |
| `recommendations_outcome_total` | counter | outcome (approved, rejected, applied_manually, superseded) | Acceptance |
| `ratings_average` | gauge | use_case | Validation |

### 5.3 Traces (distributed)

OpenTelemetry spans per request and per run step (validation, analysis, LLM call, guardrail, persist). Exporter off by default in V1; set `OTEL_EXPORTER_OTLP_ENDPOINT` to enable.

### 5.4 Dashboards and alarms (V1)

- Ops dashboard: request rate, error rate, run duration, LLM latency, LLM cost per day.
- AI ops dashboard: acceptance rate by use case, pushback rate by layer and reason, guardrail hits, average rating per scenario, token use per run.
- Alarms: from `12_...` and `10_...` (three in V1).

## 6. AI ops (model and prompt lifecycle)

| Practice | V1 |
|---|---|
| Prompt versioning | `prompt_id` + `prompt_version` on every call; prompts in files |
| Model version pinning | `LLM_MODEL` env; changes recorded in `decision_log.md` |
| Evaluation before change | Run the 15-scenario set and the answer-key checks before any prompt or model change is deployed |
| Drift | Monitor acceptance rate and average rating per week; a drop of more than 10 points opens an improvement item |
| Cost | Tokens and cost per run; cap per run (`RUN_COST_CAP_USD`) |
| Rollback | Previous prompt version via `PROMPT_VERSION_OVERRIDES`; previous image via deploy |

## 7. Traceability to requirements

| Requirement | Where traced |
|---|---|
| Challenge: link explanations to campaign data | Layers 1 and 2, evidence refs |
| Challenge: label assumptions | `is_assumption` and layer 4 |
| Challenge: separate observed from projected | Layer 1 vs layer 3/4; G-16 |
| Challenge: human approval before live change | `13_...`; `approvals` |
| Challenge: approval history | `approvals`, `pushbacks`, `audit_events` |
| I-18: four layers | This document |
| I-17: traceability and auditability | Sections 2 and 4 |
| I-15: feedback loop | `15_...` |

## 8. What is not verified in V1

- Whether the traces are complete under concurrent runs (single-run tests only).
- Whether audit events are tamper-evident (designed, not enforced).
- Whether the confidence score is calibrated (needs validation data; in V1 it is a heuristic and labelled as such).
