# EU AI Act risk classification memo (draft)

Status: Draft (added 2026-12-11)
Checklist items covered: LEG-12, LEG-13
Owner role: AI governance (with Legal)

Regulatory references (EU AI Act, Regulation (EU) 2024/1689) are pointers, not legal advice. Article numbers and dates must be checked by Legal.

## 1. System described

| Item | Fact | Evidence |
|---|---|---|
| Purpose | Helps media planners build a channel and budget plan from a client brief (strategy) and propose in-flight budget and setting changes for a DV360 campaign (optimization) | `doc/01_product_vision_and_scope.md` |
| Users | Internal planners and admins of the agency (`admin`, `end_user` roles) | `platform_svc/migrations/0001_v1.sql` lines 13-21 |
| Data | Aggregated campaign delivery and cost data (impressions, spend, clicks), brief values; no person-level records | `doc/compliance/privacy_data_inventory_ropa.md` |
| Model | Third-party general-purpose LLM via a configurable adapter; temperature 0 | `doc/compliance/legal_subprocessor_register.md` |
| Human oversight | AI proposes only. A named human approves an exact plan version (hash) before export. No write-back to any ad platform | `doc/governance/19_optimization_v1_controls.md` section 5; `approvals` table |
| Effect on people | Decides where advertising money goes for a business campaign. Does not decide about any natural person | - |

## 2. Classification reasoning

| Test | Answer | Reason |
|---|---|---|
| Prohibited practice (Art. 5)? | No | No manipulation of persons, no social scoring, no biometric use, no emotion recognition. Users are professional planners |
| High-risk via product safety law (Art. 6(1), Annex I)? | No | Not a safety component of a regulated product |
| High-risk via Annex III (Art. 6(2))? | No (expected) | Not biometrics, critical infrastructure, education, employment, essential services or credit, law enforcement, migration, justice or elections. Budget allocation for ad campaigns is not listed |
| Transparency duties (Art. 50)? | Partly | Chat with planners is an AI interaction (Art. 50(1)); outputs are AI-generated text (Art. 50(2)). See section 3 |
| General-purpose AI model provider duties (Art. 53)? | No for V1 | The product uses third-party models. The planned domain SLM fine-tune (`doc/architecture/18_domain_slm_finetuning_v1.md`) must be re-checked (trigger T7) |
| AI literacy (Art. 4) | Applies | Planners and admins need training on what the tool can and cannot do |

Draft conclusion: **limited risk** (transparency duties) for the deployed use, otherwise minimal risk. Not high-risk under Annex III.

## 3. Transparency duties and current evidence

| Duty | Current state | Evidence | Gap |
|---|---|---|---|
| Users know they use AI | Banner on every page: "Synthetic demo data · AI proposes only · nothing is sent to an ad platform" | `frontend_svc/src/App.jsx` lines 36-42 | Banner does not say "AI-generated" or "needs human review" in those words; no screenshot on file |
| Outputs need human review before use | Approval dialog; export only after approval (`APPROVAL_REQUIRED`) | `frontend_svc/src/components/ApproveModal.jsx`; `platform_svc/src/platform_svc/services/plan_runs.py` lines 505-510 | None in code; wording draft in `legal_notices_and_terms_drafts.md` |
| Observed vs projected kept apart | Projections in a separate labelled block | `doc/governance/19_optimization_v1_controls.md` section 2 | - |
| AI output marked in exports | Excel export carries provider, model and approval sheet | `doc/governance/19_optimization_v1_controls.md` section 1 | No explicit "AI-generated recommendation" label confirmed in the Excel; Not verified |

## 4. Re-classification triggers

Re-run this memo when any of these happen:

| # | Trigger |
|---|---|
| T1 | The tool decides or scores anything about people (for example planner performance from feedback ratings or audit events) → possible Annex III employment use |
| T2 | Person-level or audience-level personal data is ingested, or the tool proposes targeting of individuals or of minors |
| T3 | The tool writes changes to a live ad platform without a human approval |
| T4 | Use for political, election, housing, employment or credit advertising (special ad categories; also EU political advertising rules) |
| T5 | Users outside the agency (client staff or consumers) use the chat |
| T6 | Outputs are published to the public as AI-generated text |
| T7 | The domain SLM is trained and offered to others, or a model is substantially modified |
| T8 | New EU guidance or delegated acts change Annex III or Art. 50 |

## 5. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | Memo not reviewed by Legal or AI governance; no AI register entry | LEG-12 Partially complete |
| 2 | UI banner exists but lacks explicit "AI-generated, needs human review" wording; no screenshot evidence | LEG-13 Partially complete |
| 3 | AI literacy training for planners not planned | Open |
| 4 | Machine-readable marking of AI text (Art. 50(2)) not assessed | Open, Legal to advise |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| AI governance | | | |
| Legal | | | |
