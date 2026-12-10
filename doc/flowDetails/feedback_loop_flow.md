# Flow — Feedback and improvement loop

Status: **Proposal for Gate A.** Diagram: `doc/flowDetails/feedback_loop_flow.drawio`. Detail in `doc/governance/15_testing_validation_feedback_loop.md`.

## Trigger

An SME or planner finishes reviewing a run or recommendation and submits a rating, or a validator completes a scenario in the 15-scenario set.

## Steps

| # | UI action | API (method, path) | Handler and service | Writes | Reads |
|---|---|---|---|---|---|
| 1 | Open the output and its layers | `GET /api/platform/v1/runs/{trace_id}/traces` | platform | — | `platform.reasoning_traces` |
| 2 | Rate 1 to 5 with reason codes and comment | `POST /api/platform/v1/feedback` | platform: feedback service | `platform.feedback_ratings`, `platform.audit_events` | — |
| 3 | (Optional) pushback on a layer | `POST /api/platform/v1/pushbacks` | platform | `platform.pushbacks` | — |
| 4 | Daily triage (governance or product owner) | `GET /api/platform/v1/feedback?target_type=&scenario_id=` | platform | — | `platform.feedback_ratings` |
| 5 | Classify and create improvement item | (V1: decision log entry; V2: `platform.improvement_items`) | Product owner | `doc/decisions/decision_log.md` or `improvement_items` | Feedback |
| 6 | Update the approved design if behaviour changes | (docs first) | Product owner and engineering | `doc/` files, `DOC_INDEX.csv` | — |
| 7 | Change prompt or code, versioned | (engineering) | Strategy or optimization service | Prompt files with new `prompt_version`, code | — |
| 8 | Regression: 15 scenarios and T2 checks | (test harness) | Test harness | `platform.test_scenarios` results (V1 table `test_runs`, added in Phase 2) | Pack, answer key (test only) |
| 9 | Show before and after to SMEs | `GET /api/platform/v1/feedback` (filtered by scenario) | platform | — | `platform.feedback_ratings` |
| 10 | Close item with evidence | (decision log update) | Product owner | `decision_log.md` | — |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Rating ≤ 2 with reason `numbers_wrong`? | Same-day T2 check | Standard triage |
| Behaviour change? | Doc change and approval first (I-26) | Direct fix allowed (for example typo) |
| Regression passes (15 scenarios, T2 checks)? | Release | Fix and repeat |
| Average rating ≥ 3.5 (acceptance)? | Phase 3 passes | Next iteration |

## Error exits

- No rating given for a run: a prompt to rate appears on the next visit; not blocking.
- Rating submitted for a non-existent target: `NOT_FOUND`.
- Feedback write fails: the UI keeps the draft in memory and retries once; the user sees a message.

## Not verified in V1

- Whether 15 scenarios give enough signal (direction only).
- Whether SMEs rate consistently (inter-rater check on 3 scenarios).
