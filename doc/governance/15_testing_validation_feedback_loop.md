# 15 — Testing, End-User Validation, SME Feedback and the Improvement Loop

Status: **Proposal for Gate A.** Requirement I-15. Whiteboard items: "5 test cases per scenario" (V2), "closed-loop consultancy in step 1" (V2), "feedback loop per use case: 3 cases × 5 feedback = 15 scenarios" (V1). Diagram: `doc/flowDetails/feedback_loop_flow.drawio`.

## 1. Four layers of testing

| Layer | What is tested | Tools and data | Owner | When |
|---|---|---|---|---|
| **T1 Technical** | Units, API contracts, DB constraints, auth rules, start-up checks, upload checks | pytest, contract tests against OpenAPI, DB tests | Engineering | Every change |
| **T2 Numeric** | Pacing, KPI index, quadrant, costing and budget sums against the answer key | `_answer_key/daily_line_item_truth.csv`, `scenario_key.csv` in the test harness only | Engineering with SME | Every change to the pipeline |
| **T3 AI quality** | Schema validity, grounding, guardrail behaviour, no invented facts, pushback paths | Golden scenarios, mock and real provider runs, grounding checks | Engineering with SME | Every prompt or model change |
| **T4 End-user and SME validation** | Usefulness, correctness, clarity, trust | 15-scenario rating set, structured interviews, think-aloud sessions | Product owner with SMEs | Phase 3 and each release |

Tests are not mocked where the risk is in the boundary (database, file parsing, provider payloads). Mocks are used for speed in T1, and the real pack is used in T2.

## 2. The 15-scenario set (V1)

From the whiteboard: "3 cases × 5 feedback = 15 scenarios for model" with ratings **very good, good, average, bad, very bad**.

Structure:

| Use case | Scenario ids | What it covers |
|---|---|---|
| UC-1 Strategy | `UC1-R1` … `UC1-R5` | Five briefs or dataset-based plans, each to be rated against the five ratings |
| UC-2 Optimization | `UC2-R1` … `UC2-R5` | Five flight windows or campaigns |
| Third use case (open, C-02) | `UC3-R1` … `UC3-R5` | To be defined by the product owner |

Each scenario records: input references (dataset version, brief id, window), expected behaviour in words, expected key values where known (from the answer key), and the rating given by the SME or validator.

Important: a "very bad" scenario is also a valid test. Its purpose is to check that the engine declines or flags correctly. For example, a brief with budget below the minimum viable spend must show the warning, not a plan.

## 3. Rating and feedback capture

### 3.1 The rating form (one per run or recommendation)

| Field | Values |
|---|---|
| Rating | 1 very bad, 2 bad, 3 average, 4 good, 5 very good |
| Reason codes (multi-select) | `numbers_wrong`, `wrong_channel_mix`, `unrealistic_assumption`, `missed_constraint`, `unclear_explanation`, `missing_risk`, `too_generic`, `good_evidence`, `good_structure`, `other` |
| Layer tag | Which layer the feedback is about (observed, analysed, proposed, justified) |
| Comment | Free text, optional, max 1,000 characters |
| Would you use this? | Yes, with changes; No (checked in UI as a secondary field, stored in `reason_codes` context) |

Stored in `platform.feedback_ratings`. Ratings are linked to `scenario_id` when given.

### 3.2 Who rates

- SMEs (media planners and account leads) rate the scenarios.
- The product owner rates a subset for consistency (inter-rater check on 3 scenarios).
- No self-rating by the engineer who built the scenario.

### 3.3 How many

15 scenarios, each rated by at least two raters where available, giving 30 ratings in V1. A minimum of 2 raters per scenario is a target, not a gate, given the time.

## 4. Closed loop: from feedback to improvement

```
rating + reason + comment
   → triage (daily in the validation week; weekly after)
   → classify: data issue | calculation issue | prompt issue | guardrail issue | UX issue | scope request
   → create improvement_items (V2 table; V1 uses a spreadsheet-free list in decision_log)
   → fix in docs first if it changes behaviour (I-26)
   → fix in code or prompt (prompt versioned)
   → regression: re-run the 15 scenarios and T2 checks
   → release note and rating comparison (before and after)
   → close item with the evidence
```

Rules:

1. A rating of "bad" or "very bad" with reason `numbers_wrong` is triaged within one working day and always gets a T2 check.
2. A prompt change needs a new `prompt_version` and a scenario re-run before deploy.
3. Improvements are shown back to SMEs in the next session ("you said, we did").
4. Feedback is never used to score individual people.

## 5. SME validation sessions (proposed plan)

| Session | Length | Input | Output |
|---|---|---|---|
| S0 Walk-through | 30 min | Demo of UC-1 and UC-2 on DS24 | Questions list, confusion points |
| S1 Rate UC-1 | 45 min | UC1-R1..R5 | Ratings and reasons |
| S2 Rate UC-2 | 45 min | UC2-R1..R5 | Ratings and reasons |
| S3 Pushback practice | 30 min | One output per use case | Did the pushback flow work? Time taken |
| S4 Summary | 20 min | All ratings | Top 5 improvements, V2 candidates |

## 6. Acceptance criteria for V1 (proposed, to agree at Gate B)

| Criterion | Target |
|---|---|
| T1 tests pass | 100% |
| T2 numeric checks | 100% of budget sums; pacing and KPI index within tolerance; quadrant ≥ 90% of line-days |
| T3 grounding | 0 ungrounded numbers in the 15 scenarios' outputs |
| T4 average rating | ≥ 3.5 across the 15 scenarios, and no scenario rated "very bad" that is not explained |
| Process | 100% of runs have ratings or a logged reason for no rating |

## 7. Evaluation of the engine versus a baseline

Each use case is also compared with a simple baseline:

- UC-1 baseline: current budget split from the brief, or equal split by lead channel.
- UC-2 baseline: "keep current budget" and a rule-only quadrant (no LLM).

The report shows where the engine adds value and where it does not. This is a challenge requirement (compare with a simple baseline).

## 8. Test data management

- The answer key and pack are the source of truth for T2. They are not shipped with the product.
- SME-written scenarios are stored in `platform.test_scenarios` (input and expected references, not the input rows).
- Tests that call the real LLM are tagged and run in demo, not on every commit (cost and time).

## 9. Reporting

- A one-page validation report after Phase 3 (challenge deliverable): scenarios, ratings distribution, top issues, changes made, what is still open.
- Stored in `doc/validation/` (created when the report is first written).

## 10. Not in V1

- Automated AI judge (LLM-as-a-judge) scores. Possible in V2 once SME ratings give calibration data.
- Live A/B testing with real campaigns.
- Statistical significance on 15 scenarios. The set is for direction, not proof.
