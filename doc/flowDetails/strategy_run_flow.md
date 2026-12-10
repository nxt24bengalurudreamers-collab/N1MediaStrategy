# Flow — Strategy run (V1 demo)

Status: **Proposal under Gate A waiver D-028.** Diagram: `doc/flowDetails/strategy_run_flow.drawio`. Build spec: `doc/architecture/12_v1_demo_build_spec.md` sections 4, 7.1, 7.3, 7.4 and 11. Contract: `doc/data/plan_json_contract_v1.md`. Containers: `frontend_svc`, `platform_svc`, `strategy_svc`.

## Trigger

A planner in the Strategy tab chooses a use case, picks an Excel brief from their computer, and clicks **Upload and run**.

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Upload brief | `POST /api/platform/v1/uploads` (multipart `file`, `use_case_id`) | platform: upload, PII scan | `uploads` (sha256, pii_status, pii_findings), `audit_events` (`upload_stored` or `pii_blocked`) | Local form. Writes the file to the object store: `<env>/strategy/input/<upload_id>/` |
| 2 | Start run | `POST /api/strategy/v1/runs` (202) | strategy: run engine, background thread | `runs` (status `queued`, stages), `audit_events` (`run_started`) | `uploads`, `demo_use_cases.json` |
| 3 | Watch stages | `GET /api/strategy/v1/runs/{run_id}` (polled every second) | platform: run engine | — | `runs.stages_json` |
| 4 | Extracting text | (internal, stage `extracting_text`) | `platform_svc.brief`: parse IO Summary, Insertion Orders, Line Items, Guardrails by label; check IO and line budgets reconcile (G-01) | `runs.params_json` (brief, reference, priors) | Object store input file |
| 5 | Calling LLM | (internal, stage `calling_llm`) | `platform_svc.llm`: provider from `LLM_PROVIDER`, fallback from `LLM_FALLBACK_PROVIDER`. Adapter choice, retries and failover: `llm_adapter_failover_flow.md` | `llm_calls` (provider, model, latency, status, fallback), `<env>/strategy/output/<run_id>/llm/` (prompt and response) | Prompt `strategy_svc/prompts/strategy_plan.md`; payload is aggregated facts only |
| 6 | Parsing LLM output | (internal, stage `parsing_llm_output`) | JSON extract, assemble document in code, schema check. One repair retry | `llm_calls` (repair call, if any) | `platform_svc/schemas/plan_schema_v1.json` |
| 7 | Validating | (internal, stage `validating`) | Budget sums, IO and line reconciliation, flight dates, identifiers (brief ids or `PROP-`) | `plan_versions` (version 1, `valid`, `validation_json`), `reasoning_traces` (four layers) | — |
| 8 | Saved | (internal, stage `saved`) | Writes plan JSON | `<env>/strategy/output/<run_id>/plan_v1.json`; `runs.status` = `succeeded` | — |
| 9 | View plan and versions | `GET /api/strategy/v1/runs/{run_id}/plan`, `GET .../versions` | strategy: run engine | — | `plan_versions`, object store |
| 10 | Ask or change in chat | `POST /api/strategy/v1/runs/{run_id}/chat` (`{message}`) | strategy: chat. Reasoning-only reply, or a regenerated plan body that goes through steps 6 and 7 | `chat_messages` (user and assistant, four layers), `plan_versions` (new version, if regenerated), `llm_calls`, `audit_events` (`chat_turn`) | `chat_messages` (last 10), current plan |
| 11 | Preview approval | `POST /api/strategy/v1/runs/{run_id}/approval/preview` | platform | — | latest valid plan |
| 12 | Approve | `POST /api/strategy/v1/runs/{run_id}/approval` (`{plan_version, decision: "approve"}`, 201) | platform: approval; strategy: Excel writer | `approvals` (plan_version, plan sha256, approved_by), `runs.approval_status` = `approved`, object store `<env>/strategy/output/<run_id>/final_plan_<run_id>.xlsx`, `audit_events` (`plan_approved`, `export_created`) | latest valid plan |
| 13 | Download | `GET /api/strategy/v1/runs/{run_id}/export` | platform (`export_downloaded` audit) | `audit_events` (`export_downloaded`) | Excel file |
| 14 | Rate the run (optional) | `POST /api/platform/v1/feedback` (`{run_id, rating 1 to 5, comment}`, 201) | platform | `feedback_ratings`, `audit_events` (`feedback_recorded`) | `runs` (must be in env) |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Upload contains direct identifiers? (PII scan) | Continue (stored clean) | `422 PII_BLOCKED`, columns named, upload not stored, audit `pii_blocked` |
| File under `_answer_key`? | — | `422 ANSWER_KEY_FILE_REJECTED` |
| Brief has the required sheets and labels? | Continue | `run failed` with `BRIEF_INVALID` at `extracting_text` |
| IO budgets add to total; line budgets add to IO (G-01)? | Continue | `run failed` with `BUDGET_MISMATCH` |
| Output is valid JSON and passes the schema? | Continue | One repair retry; if still invalid, `run needs_review` with `LLM_INVALID_OUTPUT` |
| Allocated ≤ budget total? | Continue | Version saved as invalid, `run needs_review` with `BUDGET_EXCEEDED` |
| Identifiers all from the brief (or `PROP-`)? | Continue | Version saved as invalid, `needs_review` with `GROUNDING_FAILED` |
| Chat change makes a valid version? | New version, `run succeeded` | Version saved as invalid, `run needs_review`; the planner is told why |
| Latest version valid and run `succeeded` at approval? | Approve | `409 STATE_CONFLICT`; or `409 STALE_PLAN_VERSION` if a newer version exists |

## Error exits

| Error | Caller-visible shape | Retry |
|---|---|---|
| `PII_BLOCKED` | `422` envelope with `details.columns` | Remove the identifiers and upload again |
| `FILE_TYPE_NOT_ALLOWED` | `422` | Upload the accepted type |
| `BRIEF_INVALID`, `BUDGET_MISMATCH` | Run `failed` with code and message | Fix the brief and upload again |
| `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED` | Run `failed` (`calling_llm`); chat returns `502` and the plan is unchanged | Run again or change provider; fallback applies only if `LLM_FALLBACK_PROVIDER` is set, and is labelled `fallback=true` |
| `LLM_INVALID_OUTPUT` | Run `needs_review` | Ask in chat or run again |
| `STATE_CONFLICT` | `409` | Wait until the run is ready |
| `STALE_PLAN_VERSION` | `409` | Review the latest version and approve it |
| `APPROVAL_REQUIRED` | `409` on export | Approve first |

## Background and state

- The run executes in a background thread started by step 2. The API returns `202` at once.
- Stage state is written to `runs.stages_json` at each change. The UI polls it. A process restart in V1 leaves a run `running`; re-run from the upload (see open items).
- Chat is synchronous. It is refused (`409`) while the run is `queued` or `running`.

## Not verified in V1

- Behaviour with the live Dentsu, Bedrock, Vertex AI or OpenRouter endpoint (the demo uses the mock provider; `LLM_PROVIDER=mock`). The OpenRouter adapter is planned (D-047).
- Quality of the split against an SME playbook (Q-058).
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
