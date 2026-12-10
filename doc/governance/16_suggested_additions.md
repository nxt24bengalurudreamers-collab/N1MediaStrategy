# 16 — Suggested Additions for a Comprehensive Product

Status: **Suggestions for the product owner to accept, defer or reject** (I-21). Each item notes its suggested version. Nothing here is in V1 unless marked so.

## 1. Product features

| # | Suggestion | Why | Version |
|---|---|---|---|
| S-01 | Scenario simulator: "what if budget moves X% from A to B", with projected range | Planners ask this first; supports the whiteboard "forecast and scenarios" box | V1 (simple) / V2 (full) |
| S-02 | Time-evolution quadrant chart (dots move over time) | Whiteboard item; shows trend, not a single snapshot | V2 |
| S-03 | Flighting planner with launch burst, sustain and final push | Playbook flighting | V2 |
| S-04 | Export: one-page recommendation (PDF or PPTX) and the Dentsu-template pitch deck | Challenge deliverable | V1 manual, V2 automated |
| S-05 | Client-facing summary view with masking | Client-safe outputs | V2 |
| S-06 | Pre-launch QA check: plan versus trafficking sheet and platform settings | Playbook step 5; challenge track CH025 | V2 |
| S-07 | Historical memory of past runs and outcomes | Whiteboard item; learns from `applied_manually` outcomes | V2 |
| S-08 | Masked chatbot over campaign data | Whiteboard item; questions with masked details | V2 |
| S-09 | Consultancy in step 1 (closed loop) | Whiteboard item | V2 |
| S-10 | Connectors to DV360, CM360, Google Ads, Meta APIs | Removes manual file uploads | V2 |
| S-11 | Change log and learning-phase tracker | Playbook; avoids false alarms | V1 (read only from history file) |
| S-12 | Alerts: daily pacing and tracking health | Playbook daily cadence | V2 |

## 2. AI and model

| # | Suggestion | Why | Version |
|---|---|---|---|
| S-13 | Rule-based baseline engine always on, LLM as explainer and proposer | Trust, cost, and a comparison point | V1 |
| S-14 | Calibrated confidence (from validation data) | Confidence must mean something | V2 |
| S-15 | LLM-as-judge with SME calibration | Scales evaluation | V2 |
| S-16 | Prompt registry UI for governance officer | Change control | V2 |
| S-17 | Model routing (cheap model for extraction, strong model for reasoning) | Cost control | V2 |
| S-18 | Synthetic-data generator for test cases (kept separate from client data) | More test coverage | V2 |

## 3. Governance, risk and compliance

| # | Suggestion | Why | Version |
|---|---|---|---|
| S-19 | AI use register: each model, purpose, owner, risk tier | Many firms require one | V1 (simple table in docs) |
| S-20 | DPIA or AI impact assessment template, completed before real data | Legal gate G-C | V1 (template) |
| S-21 | Data processing register per client and market | Privacy compliance | V2 |
| S-22 | Model cards for the engine and each prompt | Explainability for audits | V1 (short) |
| S-23 | Tamper-evident audit log (hash chain) | Auditability | V2 (designed in V1) |
| S-24 | Role-based row-level security by client | Multi-client safety | V2 |
| S-25 | Retention automation and data subject request workflow | Privacy | V2 |
| S-26 | Brand-safety and restricted-category list managed by governance | Guardrail G-14 | V1 (static), V2 (managed) |
| S-27 | Kill switch and incident playbook | Safety | V1 (flag), V2 (runbook drills) |

## 4. Operations and platform

| # | Suggestion | Why | Version |
|---|---|---|---|
| S-28 | Job queue for runs (SQS or similar) and worker container | Scale and reliability | V2 |
| S-29 | Backups tested with a restore drill | Reliability | V2 |
| S-30 | Infrastructure cost dashboard and budget alerts | Cost control | V1 (alert), V2 (dashboard) |
| S-31 | Feature flags service | Safe releases | V2 (env flags in V1) |
| S-32 | Performance test on 30 datasets in parallel | Scalability roadmap evidence | V2 |
| S-33 | Accessibility (WCAG 2.1 AA) review of UI | Inclusive product | V2 |
| S-34 | Localisation: currency, date, number formats, language packs | Multi-market (US, UK, IN, DE and others in the pack) | V2 |

## 5. Users and change management

| # | Suggestion | Why | Version |
|---|---|---|---|
| S-35 | Training pack: five-minute videos and a one-page guide per role | Adoption | V2 |
| S-36 | Onboarding checklist per role | Adoption | V1 (short list) |
| S-37 | Feedback button on every screen, not only on runs | Richer SME feedback | V2 |
| S-38 | Usage analytics (weekly active users, runs per user, time to decision) | Product metrics | V2 |
| S-39 | Support path: named owner and response times | Trust | V1 (contact list) |

## 6. Delivery and documentation (challenge deliverables)

| # | Deliverable | Status |
|---|---|---|
| D-A | Working prototype demo (DS24 pack, UC-1 and UC-2) | Phase 2 |
| D-B | One-page recommendation: use, impact, limitations | After Phase 2 |
| D-C | Source code | Phase 2 |
| D-D | Solution architecture | `doc/architecture/` (Phase 1) |
| D-E | Scalability roadmap | Section 4 of `04_system_architecture.md` expanded in V2 |
| D-F | Pitch deck (Dentsu PowerPoint template in `platform_svc/doc/`) | After Phase 3 |
| D-G | API documentation | `doc/api/09_api_contract.md` plus generated OpenAPI |
| D-H | ERD | `doc/data/07_data_model_erd.md` (Mermaid); draw.io version to add |
| D-I | Runbooks | `deployement/runbooks/` |
| D-J | Model cards and AI use register | S-19, S-22 |

## 7. Priorities (proposed)

Top five to add to the V1 backlog if time allows, in this order: S-13 baseline, S-11 change log read, S-04 one-page export, S-01 simple scenarios, S-36 onboarding list. Everything else waits for V2 feedback.
