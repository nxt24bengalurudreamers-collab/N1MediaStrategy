# 01 — Product Vision and Scope

Status: **Proposal for alignment (Phase 1).** Owner: product owner. Source: challenge CH031 "AI Media Strategy & Optimization Engine", the Media Strategy & Optimization Playbook v2, the CH031 DV360 dataset pack, and the alignment whiteboard photos.

## 1. Problem

Media planners take a client brief and budget and must choose a cross-platform mix (Social, Search, Programmatic). Once a campaign is live, they must explain spend and performance changes and decide what to change. Today this is manual, slow and hard to audit. Recommendations often lack visible assumptions, evidence or an approval trail.

## 2. Vision

An AI-assisted engine that:

- turns a client brief into a **costed media plan** that stays within budget and constraints (**Strategy**), and
- reads **live campaign data**, classifies each line item, explains what changed and why, and drafts **optimization recommendations** for **human approval** (**Optimization**).

Every AI output is traceable: what it observed, what it analysed, what it proposes, and why. Humans approve before anything changes.

## 3. Use cases

### UC-1 Strategy (pre-launch)

1. Planner uploads a **signed IO / media brief** (Excel workbook) and optional planning references.
2. Engine extracts objectives, primary KPI, budget (net or gross, currency), flight dates, markets, guardrails, and line-level constraints.
3. Engine proposes a **channel mix and budget split** (lead and support roles), flighting, and expected deliverables. It labels every assumption (rates, seasonality, fees).
4. Planner reviews, pushes back at any layer, refines in chat (HITL), and approves the plan.

### UC-2 Optimization (in flight)

1. Planner uploads DV360-style reports (standard daily line item, floodlight, creative, geography, verification, change history) for a flight, as Excel or CSV.
2. Engine validates data, computes **pacing %** and **KPI index** per line item, and places each line in one of the **four quadrants** (Q1 protect and scale, Q2 fix efficiency, Q3 unlock delivery, Q4 rebuild or reallocate). The result is an **Insights and KPIs** set.
3. Insights and KPIs go to the LLM, which drafts an **optimization strategy** (JSON) with evidence and projected impact kept separate from observed performance.
4. Planner refines in HITL chat. Approver accepts, rejects or pushes back. Accepted items become an **optimization plan** (Excel export, and the instructions for the ad platform). Nothing is applied to a live platform by the engine.

### Flow 1 and Flow 2 (whiteboard basis)

- **Flow 1 (strategy):** client brief (Excel or doc) → upload → extract needed info → LLM → strategy JSON → HITL chat and refine → **final plan (Excel)**. A learning DB fed from the final plan is V2 memory.
- **Flow 2 (optimization):** analytics output (Excel, DV360 and others) → insights and KPIs → LLM → optimization strategy JSON → HITL chat and refine → optimization plan to ad platforms. Memory of historical runs is V2.

## 4. Mapping to the challenge statement (CH031)

| Challenge requirement | Where it is met |
|---|---|
| Brief intake: objectives, audiences, markets, budget limits | UC-1 step 2; `strategy_requests`; `06_config_env_vars.md` |
| Media mix: channel allocations with explanation | UC-1 step 3; `channel_allocations`; `strategy_recommendations` |
| Performance review: meaningful spend and KPI changes | UC-2 step 2; `pacing_snapshots` |
| Optimization drafts with supporting evidence | UC-2 step 3; `optimization_actions` |
| Approval history: reviewer decisions and proposed updates | `approvals`, `pushbacks`, `audit_events` |
| Keep allocations within supplied budget and constraints | Guardrail G-01 and G-02 in `11_governance_guardrails.md` |
| Link explanations to campaign data and label assumptions | `reasoning_traces` (observed and analysed layers), assumption labels |
| Separate observed performance from projected outcomes | Separate fields `observed_*` and `projected_*` in API and UI |
| Require human approval before live changes | `hitl_pushback_approval`; no write-back in V1 |
| Deliverables: prototype, media plan, optimization recommendation, one-page note, source, architecture, scalability roadmap, pitch deck | `doc/` and `deployement/`; pitch deck uses the Dentsu template |

## 5. Scope for V1 (the 2-hour slice)

V1 is deliberately thin. It proves the loop end to end, not every feature.

**In scope**

- Upload one IO workbook (Excel) or client brief (Excel, docx or PDF) and one DV360 standard daily report for a dataset (for example DS24).
- Export the final strategy plan and the optimization plan as Excel (decision D-020).
- UC-1: generate one costed channel plan that respects the budget and the guardrails, with the four-layer reasoning.
- UC-2: compute pacing and KPI index, classify quadrants, and generate optimization drafts for off-target lines.
- Pushback on any layer (creates a `pushbacks` row and re-runs that step).
- Approve or reject each recommendation. Approval history visible.
- Feedback rating (very bad, bad, average, good, very good) with reason and comment, per run. This feeds the 15-scenario test set (see `15_testing_validation_feedback_loop.md`).
- Audit events for every state change.
- Deploy the four containers to one dev environment, configured by environment variables.

**Out of scope for V1** (moved to V2 or later; see `16_suggested_additions.md`)

- Live connectors to DV360, Meta, Google Ads, CM360 APIs (V1 uses files).
- Automatic write-back or execution on any platform.
- Full RBAC and SSO (V1 uses a local stub, configured by `AUTH_MODE`).
- Historical memory and chatbot over campaign data (whiteboard items marked V2).
- Creator, brand-guideline, RFP, proactive-insights and other challenge tracks.
- Multi-tenant isolation beyond a project scope.

## 6. Whiteboard items mapped to version

| Whiteboard item | Version | Note |
|---|---|---|
| Flow 1: client brief (Excel or doc) → upload → extract needed info → AI → strategy JSON → HITL chat and refine → final plan | V1 | Core of UC-1 |
| Client brief → AI media strategy → media plan → forecast and scenarios → budget allocation change → performance intelligence → AI recommendations → human approval → execution authorisation → audit trail → learn and compliance | V1 (to audit trail); learn and compliance partly V2 | Full loop in `02_development_philosophy_and_phases.md` |
| Search, Social, Programmatic channel trees; markets (US, UK, India) | V1 with the playbook rules | Channel availability is data, not code (for example TikTok not in India) |
| Four-quadrant scatter with dots that move over time | V1 (static quadrant), V2 (time evolution) | 15 scenario dots in V1 test set |
| Weighted single KPI | V1 | Defined in `01` glossary and `decision_log.md` D-012 |
| "Budget exceed or pending" | V1 | Guardrail G-01 |
| Ensure language is synced between domain and tech | Ongoing | Glossary is the single source (`03_glossary.md`) |
| "Existing AI tool list useful for this use case" and "List of guardrails (domain)" | Open | Guardrail list in `11_governance_guardrails.md` is a first draft; SME list needed |
| SME playbook or guide (V1) | V1 | The Playbook v2 is the SME source |
| 5 test cases per scenario; consultancy in step 1 (closed loop); chatbot for DAS with historical learning (masked campaign details); memory of historical runs | V2 | |
| Feedback loop per use case: 3 cases × 5 feedback = 15 scenarios for model | V1 | Open question C-02 on the third use case |
| Testing, legal/compliance/data privacy/PII/cyber security, governance and guardrails, presentation, documentation | Cross-cutting | `11`, `12`, `14`, `15`, and the pitch deck |

## 7. Success measures (proposed)

| Measure | Target for V1 | Source |
|---|---|---|
| Plan respects budget and guardrails | 100% of generated plans | Automated check |
| Every number in an output traces to an observed row or labelled assumption | 100% | Trace check |
| Pacing and KPI index match the answer key | Within agreed tolerance (to be set by SME) | `daily_line_item_truth.csv` |
| Quadrant classification matches the answer key | ≥ 90% of line-days (proposed) | `scenario_key.csv` |
| SME rating average on the 15 scenarios | ≥ "good" | Feedback ratings |
| Recommendations approved, rejected, or pushed back | Captured for 100% of runs | `approvals`, `pushbacks` |

## 8. Assumptions (to confirm, see CSV)

- Market focus for V1 is India (dataset DS24 and the playbook's India rule), with other markets supported by configuration.
- Currency is taken from the IO workbook (INR in DS24), not hard-coded.
- Datasets in the pack are synthetic. Real client data needs a separate privacy review before use.
- The engine recommends and drafts only. Humans execute in the ad platforms.
