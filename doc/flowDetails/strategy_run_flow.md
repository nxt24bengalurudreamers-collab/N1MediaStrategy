# Flow — Strategy run (V1.2: media brief refinement)

Status: **Accepted 2026-12-11 (owner instruction I-56).** Diagram: `doc/flowDetails/strategy_run_flow.drawio`. Design: `doc/data/strategy_brief_refinement_v1.md`. Engine (stages, versions, chat, approval): `doc/architecture/12_v1_demo_build_spec.md` sections 7 and 11. Containers: `frontend_svc`, `platform_svc`, `strategy_svc`.

## Trigger

A planner in the Strategy tab chooses a use case, picks an Excel brief from their computer, and clicks **Upload and run**.

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Upload brief | `POST /api/platform/v1/uploads` (multipart `file`, `use_case_id`) | platform: upload, PII scan | `uploads` (sha256, pii_status, pii_findings), `audit_events` (`upload_stored` or `pii_blocked`) | Local form. Writes the file to the object store: `<env>/strategy/input/<upload_id>/` |
| 2 | Start run | `POST /api/strategy/v1/runs` (202) | strategy: run engine, background thread | `runs` (status `queued`, stages), `audit_events` (`run_started`) | `uploads`, `demo_use_cases.json` |
| 3 | Watch stages | `GET /api/strategy/v1/runs/{run_id}` (polled every second) | platform: run engine | — | `runs.stages_json` |
| 4 | Extracting text | (internal, stage `extracting_text`) | `strategy_svc.ingest.extractors`: one DataFrame per worksheet, cell-addressed text; `ingest.profile`: brand, domain, objective, total budget and its cell | `strategy_brief_facts` (profile and sheet summary), `runs.params_json` (profile, sheet text) | Object store input file |
| 5 | Loading playbook and memory | (internal, stage `loading_context`) | `services.context`: whole playbook text (`STRATEGY_PLAYBOOK_FILE`); `services.memory`: domain match on the historical memory table (`STRATEGY_MEMORY_FILE`), at most `STRATEGY_MEMORY_MAX_ROWS` rows; **in parallel**, `ml.tool`: the ML timing forecast (three models, start date ±14 days, segment ranks; at most `ML_FORECAST_TIMEOUT_SECONDS`). Detail: `ml_timing_forecast_flow.md` | `runs.params_json` (memory campaign ids, match basis, `reference.ml_forecast`) | Playbook file; memory workbook; `ML_TIMING_DATA_FILE`, saved models |
| 6 | Calling LLM | (internal, stage `calling_llm`) | `platform_svc.llm` (provider from `LLM_PROVIDER`; `llm_adapter_failover_flow.md`). Prompt `strategy_plan.md` (`strategy.v2`) with brief text, playbook, memory rows and `ml_timing_forecast`; the answer adds `timing_recommendation` | `llm_calls`, `<env>/strategy/output/<run_id>/llm/` (prompt and response) | — |
| 7 | Parsing LLM output | (internal, stage `parsing_llm_output`) | JSON extract; required keys; 2 line items per IO. Code normalises the 3x3 matrix to 100%, sets budgets from the total, checks cell changes against the file. One repair retry | `llm_calls` (repair call, if any) | Extracted cell map |
| 8 | Validating and saved | (internal, stages `validating`, `saved`) | Budget sums, total budget cell unchanged, counts, sentence counts (warnings) | `plan_versions` (v1, `valid`), `reasoning_traces` (four layers), `<env>/strategy/output/<run_id>/plan_v1.json`; `runs.status` = `succeeded` | — |
| 9 | View plan and versions | `GET /api/strategy/v1/runs/{run_id}/plan`, `GET .../versions` | strategy: run engine | — | `plan_versions`, object store |
| 10 | Ask or change in chat | `POST /api/strategy/v1/runs/{run_id}/chat` (`{message}`) | strategy: chat. Reasoning-only reply, or a regenerated plan body that goes through steps 6 and 7 | `chat_messages` (user and assistant, four layers), `plan_versions` (new version, if regenerated), `llm_calls`, `audit_events` (`chat_turn`) | `chat_messages` (last 10), current plan |
| 11 | Preview approval | `POST /api/strategy/v1/runs/{run_id}/approval/preview` | platform | — | latest valid plan |
| 12 | Approve | `POST /api/strategy/v1/runs/{run_id}/approval` (`{plan_version, decision: "approve"}`, 201) | platform: approval; strategy: Excel writer (original sheets with changed cells and reasoning columns, plus `Insertion Order Matrix` and `Line Items`) | `approvals` (plan_version, plan sha256, approved_by), `runs.approval_status` = `approved`, object store `<env>/strategy/output/<run_id>/final_plan_<run_id>.xlsx`, `audit_events` (`plan_approved`, `export_created`) | latest valid plan |
| 13 | Download | `GET /api/strategy/v1/runs/{run_id}/export` | platform (`export_downloaded` audit) | `audit_events` (`export_downloaded`) | Excel file |
| 14 | Rate the run (optional) | `POST /api/platform/v1/feedback` (`{run_id, rating 1 to 5, comment}`, 201) | platform | `feedback_ratings`, `audit_events` (`feedback_recorded`) | `runs` (must be in env) |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Upload contains direct identifiers? (PII scan) | `422 PII_BLOCKED`, columns named, upload not stored, audit `pii_blocked` | Continue (stored clean) |
| File is an Excel workbook (`.xlsx`, `.xlsm`)? | Continue | Run `failed`, `UNSUPPORTED_FORMAT` at `extracting_text` |
| Total budget found in the brief? | Continue | Run `needs_review`, `BUDGET_NOT_FOUND` |
| Memory rows match the brief domain? | Rows in the prompt | Prompt says "no history"; the plan relies on playbook and model knowledge |
| ML forecast ready within `ML_FORECAST_TIMEOUT_SECONDS` (and switched on, inputs present)? | Forecast in the prompt and in `plan.timing` | `status: unavailable` with the reason; the run continues and timing follows the brief |
| Output is JSON with all keys and 2 line items per IO? | Continue | One repair retry; if still invalid, `needs_review`, `LLM_INVALID_OUTPUT` |
| Matrix budgets add to the total? | Continue | Version saved invalid, `needs_review`, `BUDGET_EXCEEDED` |
| A cell change touches the total budget cell? | Version saved invalid, `needs_review`, `BUDGET_CHANGED` | Continue |
| Cell change names an existing, non-empty cell? | Kept | Dropped with a warning |
| Chat change makes a valid version? | New version, `run succeeded` | Version saved invalid, `run needs_review`; the planner is told why |
| Latest version valid and run `succeeded` at approval? | Approve | `409 STATE_CONFLICT`; or `409 STALE_PLAN_VERSION` if a newer version exists |

## Error exits

| Error | Caller-visible shape | Retry |
|---|---|---|
| `PII_BLOCKED` | `422` envelope with `details.columns` | Remove the identifiers and upload again |
| `FILE_TYPE_NOT_ALLOWED`, `UNSUPPORTED_FORMAT` | `422`, or run `failed` | Upload an Excel brief |
| `BUDGET_NOT_FOUND` | Run `needs_review` | Add a "Total budget" label and value to the brief |
| `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED` | Run `failed` (`calling_llm`); chat returns `502` and the plan is unchanged | Run again or change provider |
| `LLM_INVALID_OUTPUT` | Run `needs_review` | Run again |
| `BUDGET_EXCEEDED`, `BUDGET_CHANGED` | Run `needs_review` with the invalid version visible | Ask for a corrected plan in chat |
| `STATE_CONFLICT`, `STALE_PLAN_VERSION`, `APPROVAL_REQUIRED` | `409` | Wait, review the latest version, or approve first |

## Background and state

- The run executes in a background thread started by step 2. The API returns `202` at once.
- Stage state is written to `runs.stages_json` at each change. The UI polls it. A process restart in V1 leaves a run `running`; re-run from the upload (see open items).
- Chat is synchronous. It is refused (`409`) while the run is `queued` or `running`.

## Not verified in V1

- Behaviour with the live Dentsu, Bedrock or Vertex AI endpoint (the demo uses OpenRouter, D-058; tests use the mock provider).
- Quality of the split and of the justifications against SME judgement (Q-058, Q-065).
- Several runs in parallel on the same upload.

## Carried from the earlier full design (deferred, not in V1)

The earlier four-container design of this flow had these gates and steps. They are not in the V1 build. They stay here so the V2 PRD can take them up. Source: the earlier version of this file, in git history at `a52fbc0`.

| Item | Earlier design | Status |
|---|---|---|
| Minimum spend for lead and support roles (G-03) | Warning; drop the channel with an explanation | V2 |
| Channel available in market (G-18) | Drop an unavailable channel for the market (for example TikTok in India) | V2 (V1 has no market rules) |
| Pushback on a layer, then re-run with `parent_run_id` | `POST /api/platform/v1/pushbacks`, `POST /api/strategy/v1/runs/{run_id}/rerun` | V2 (V1 uses chat, not a pushback record) |
| Submit a recommendation for approval, with an approval matrix | `POST /api/strategy/v1/recommendations/{id}/submit`, `POST /api/platform/v1/approvals/{id}/decision` | V2 (V1 approves the whole plan) |
| Rate the run with a feedback record | `POST /api/platform/v1/feedback` | Built in V1 (`feedback_ratings`) |
| LLM cost cap | Run `failed` with partial trace; cap raised by admin | V2 (no cost cap in V1) |
| Structured `guardrail_violations` table | Written when a guardrail fails | V2 (V1 keeps guardrail status in the plan) |
