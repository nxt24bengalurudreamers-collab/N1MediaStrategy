# Plan JSON contract v1 (strategy and optimization)

Status: **Proposal under Gate A waiver D-028.** Decision: D-033. Build spec: `doc/architecture/12_v1_demo_build_spec.md` sections 7, 10 and 12.

Machine-readable contracts (the code validates against these):

- Plan document: `platform_svc/schemas/plan_schema_v1.json` (`schema_version` = `plan.v1`).
- Chat turn: `platform_svc/schemas/chat_response_schema_v1.json`.

This page explains them. If a schema and this page disagree, the schema wins and this page is corrected in the same change.

---

## 1. Who writes what

The model does not produce the whole document. Code produces the parts that must be exact, and the model produces the parts that need judgement.

| Part of the plan | Written by | Why |
|---|---|---|
| `plan_meta` (ids, version, time, provider, source file hash) | Code | Traceability (I-17) |
| `campaign`, `budget` (total, currency, basis, allocated, unallocated, within_budget), `kpi`, `guardrails` | Code, from the brief or the reference brief | Grounding: figures come from the signed source, not from the model |
| `layers.observed` (facts with source cells) | Code | Observed numbers must match the file |
| `layers.analysed` (calculations with formula and inputs) | Code | Explainability and no arithmetic by the model (D-008) |
| `optimization_window`, `diagnosis` (optimization) | Code | Pacing, KPI index, quadrant are computed, not estimated |
| `channel_split`, `insertion_orders` (strategy) | Model (may be resized by code rules) | Judgement: how to split the budget |
| `actions` (optimization) | Model, inside the envelope from code | Judgement within a step-size and remaining-budget envelope |
| `projections` | Model, labelled `assumption` | Projected outcomes stay separate from observed (I-18, challenge rule) |
| `timing` (strategy) | Code: `ml` block from the ML timing tool (`kind: "projection"`); `recommendation` from the model's `timing_recommendation`, else the ML proposal (`source: ml_only`) | `doc/architecture/21_ml_timing_forecast_v1.md` section 8 |
| `layers.proposed` and `layers.justified` | Model | Reasoning, assumptions, confidence, risks, what would change the answer |
| `validation` | Code | Checks are run by code only (`checked_by: "code"`) |

The model returns only the **plan body**: `channel_split`, `insertion_orders`, `projections`, `layers.proposed`, `layers.justified` (strategy), or `actions`, `projections`, `layers.proposed`, `layers.justified` (optimization). Code then assembles the full document, validates it against `plan_schema_v1.json`, and runs the checks in section 4.

## 2. The four layers (never fewer)

Every plan version and every chat reply stores four layers. The plan schema requires all four to be non-empty.

| Layer | Meaning | Example (strategy, DS01) |
|---|---|---|
| `observed` | What the engine read, with the source cell or row | `O-01 Total budget 235300 USD, IO Summary!row 9` |
| `analysed` | What code calculated, with formula and inputs | `A-02 reconciliation difference = total - sum(IO) = 0` |
| `proposed` | What is recommended, with the numbers and constraints | `Social 30% = 70,590 USD (support)` |
| `justified` | Why, with assumptions, confidence, risks and what would change the answer | `AS-02 social CPM target 8.0 is a placeholder (confidence low)` |

Observed and projected numbers are never mixed: projections sit in their own list, each with `basis: "assumption"` or `"model"`, and in the Excel file on their own sheet.

## 3. Shape at a glance

```json
{
  "schema_version": "plan.v1",
  "use_case": "strategy",
  "plan_meta": { "plan_id": "pln_...", "run_id": "run_...", "version": 1, "parent_version": null,
                 "change_request": null, "created_at": "2026-12-10T13:00:00+00:00",
                 "provider": { "name": "mock", "model": "mock-deterministic", "fallback": false,
                               "prompt_version": "strategy.v1" },
                 "source_upload": { "upload_id": "upl_...", "filename": "00_Media_Brief_IO.xlsx",
                                    "sha256": "<64 hex>", "dataset_id": "DS01" } },
  "campaign": { "advertiser": "Northwind Snacks", "market": "US", "currency": "USD", "objective": "awareness",
                "campaign_name": "NWS_US_Awareness_Nov2026", "campaign_id": "66289165",
                "flight_start": "2026-11-15", "flight_end": "2026-12-14", "flight_days": 30,
                "as_of_date": "2026-11-24", "stage": "launch" },
  "budget": { "total": 235300, "currency": "USD", "basis": "Revenue (Adv Currency): ...",
              "allocated": 235300, "unallocated": 0, "within_budget": true },
  "kpi": { "primary_kpi": "Video completion rate", "direction": "higher_is_better",
           "target": 0.916, "good_index_threshold": 0.95 },
  "channel_split": [ { "channel": "programmatic", "share_pct": 55, "amount": 129415, "role": "lead",
                       "rationale": "..." } ],
  "insertion_orders": [ { "io_id": "76947473", "name": "...", "budget": 67980, "pacing": "even",
                          "status": "resized",
                          "line_items": [ { "line_item_id": "509195892", "name": "...", "channel": "programmatic",
                                            "platform": "DV360", "type": "Connected TV", "budget": 39215,
                                            "status": "resized",
                                            "kpi": { "name": "Video completion rate", "target": 0.916,
                                                     "direction": "higher_is_better" },
                                            "frequency_cap_per_week": 3, "start_date": "2026-11-15",
                                            "end_date": "2026-12-14", "basis": "brief" } ] } ],
  "optimization_window": null, "diagnosis": null, "actions": null,
  "guardrails": [ { "guardrail_id": "G-01", "metric": "Viewability (minimum)", "operator": ">=",
                    "threshold": 0.7, "applies_to": "...", "source": "brief",
                    "status": "not_evaluated", "observed_value": null } ],
  "projections": [ { "projection_id": "P-01", "metric": "Impressions, programmatic", "unit": "impressions",
                     "low": 16176875, "high": 32353750, "basis": "assumption", "assumption_ids": ["AS-03"] } ],
  "layers": { "observed": { "source_files": ["00_Media_Brief_IO.xlsx"], "items": [ ] },
              "analysed": { "calculations": [ ] },
              "proposed": { "summary": "...", "highlights": ["..."], "changes": [ ] },
              "justified": { "reasoning": ["..."], "assumptions": [ ], "confidence": "medium",
                             "risks": [ ], "what_would_change_the_answer": [ ] } },
  "validation": { "schema_valid": true, "budget_check": true, "grounding_check": true,
                  "warnings": [ ], "checked_by": "code" }
}
```

The numbers above are the actual DS01 output from the mock provider (version 1). Optimization plans set `channel_split` and `insertion_orders` to `null`, and fill `optimization_window`, `diagnosis` and `actions`.

## 4. Checks run by code (after the schema check)

| Check | Strategy | Optimization | Result if it fails |
|---|---|---|---|
| Schema (`plan_schema_v1.json`) | Yes | Yes | One repair retry with the errors, then `LLM_INVALID_OUTPUT` (needs review) |
| Allocated ≤ budget total | Channel amounts | Horizon actions ≤ campaign remaining | `BUDGET_EXCEEDED` (needs review; version kept as invalid) |
| Shares add to 100 (±0.1) | Yes | n/a | Warning |
| IO budgets ≤ total; line budgets add to their IO (±0.5) | Yes | n/a | `BUDGET_EXCEEDED` or warning |
| Lines inside flight dates | Yes | n/a | Warning |
| Identifiers: brief ids only, new ids start `PROP-` | Yes | Actions name only diagnosed lines | `GROUNDING_FAILED` (needs review) |
| Step size ≤ 20% per budget move (G-10) | n/a | Yes | `STEP_SIZE_EXCEEDED` (needs review) |
| No budget move on a tracking break (G-11) | n/a | Yes | `TRACKING_FIRST` (needs review) |
| Guardrail status recorded | Yes (not_evaluated) | Viewability evaluated; IVT and brand safety need file 11 | Warning |

A version that fails a blocking check is still saved with `valid: false`, so the planner can see it and ask for a change in chat. Approval requires the latest version to be valid (`STATE_CONFLICT` otherwise).

## 5. Chat turn contract

`chat_response.v1` is returned by the model for each chat message:

```json
{ "reply": "string",
  "layers": { "observed": [], "analysed": [], "proposed": [], "justified": [] },
  "regenerate_plan": false,
  "plan": null }
```

When `regenerate_plan` is true, `plan` holds the plan body from section 1. Code assembles and checks it as a new version (`parent_version` and `change_request` are set). A reasoning-only reply never creates a version.

## 6. Versioning and approval

- Version numbers start at 1 and increase by one for each regenerated plan. Old versions are kept (`plan_versions`).
- Approval names the version it approves. Approving an old version returns `STALE_PLAN_VERSION`.
- The approval records the plan's SHA-256. The Excel export carries the same hash on its Approval sheet.

## 7. Limits (V1)

- The model is not trusted with arithmetic or identifiers. Those are checked, not believed.
- Strategy allocations are proposals from prior shares (assumption AS-01). They are not SME-validated.
- The optimization envelope uses the prior run rate and the remaining budget. It is a planning band, not a forecast.
