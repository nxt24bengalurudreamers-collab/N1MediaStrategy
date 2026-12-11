# Data protection impact assessment (draft)

Status: Draft (added 2026-12-11)
Checklist items covered: PRV-14, PRV-15
Owner role: Privacy / DPO (prepared by Engineering)

Regulatory references (GDPR Art. 25, 35; India DPDP Act) are pointers, not legal advice. This DPIA is not signed. It must be signed before any real client data is processed (decision D-014, gate G-A).

## 1. Processing description

| Item | Description | Evidence |
|---|---|---|
| What | AI-assisted media planning (strategy) and in-flight DV360 optimization. Code computes all numbers; an LLM writes the proposal and reasoning; a human approves | `doc/governance/19_optimization_v1_controls.md` |
| Data | Media briefs, DV360 delivery reports (aggregated), platform settings, synthetic memory, staff accounts, chat, audit | `privacy_data_inventory_ropa.md` |
| Data subjects | Agency staff (users); staff named in change logs (excluded) | same |
| Volume (V1) | 30 synthetic campaign folders; 2 tenants; 5 users; 7 runs | Evidence note `2026-12-11_evidence_db_and_code_checks.md` |
| Systems | FastAPI services `platform_svc`, `strategy_svc`, `optimization_svc`; React `frontend_svc`; SQLite locally, Postgres `media_engine_v1` in cloud | `CLAUDE.md`; migrations |
| Recipients | Same-tenant planners; LLM provider (aggregates) | `legal_subprocessor_register.md` |
| Locations | Local workstation now; cloud region to confirm | `legal_data_residency_and_transfer_register.md` |

## 2. Necessity and proportionality

| Question | Answer |
|---|---|
| Is personal data needed for the purpose? | No. The purpose needs campaign-level aggregates only. Staff identity is needed for access and approval accountability |
| Could less data do? | Yes: ingest allow-list (not built), excluding change-history `Changed By` (done), small-cell merge (not built) |
| Is automated decision-making about people involved? | No. Decisions are about ad budgets; a human approves each plan |
| Purpose limitation | Model training on client data is a separate purpose (domain SLM) and is blocked until Q-084 is answered (`doc/governance/18_slm_learning_anonymisation.md` section 7) |

## 3. Risks and mitigations

Likelihood and impact: L low, M medium, H high (with real data).

| # | Risk | L / I | Mitigation in place | Evidence | Still needed |
|---|---|---|---|---|---|
| R1 | Identifiers in uploaded files reach storage or the model | M / H | Upload scan for e-mail, phone, card numbers, identifier headers; blocked or excluded files | `platform_svc/src/platform_svc/services/pii.py`; `platform_svc/tests/test_platform.py::test_pii_fixture_is_blocked_and_clean_sample_passes` | Detect IP, device, cookie, user and MAID patterns (PRV-04) |
| R2 | Free text (chat, planner notes, approval comments) holds personal data and reaches the model | M / M | AUP draft; 0 e-mail hits in chat and audit today | Evidence note | Scan chat before storage and LLM; warn in chat box (PRV-06) |
| R3 | Small aggregated cells single out a person | L / M | Coarse bands; one person dimension per file | `privacy_quasi_identifier_and_special_category_review.md` | Implement `PII_MIN_GROUP_SIZE` and cell threshold (PRV-08) |
| R4 | Special-category audiences processed | L / H | None found in pack | same | Sensitive label flag and drop (PRV-09) |
| R5 | Cross-tenant leakage | L / H | `environment_id` on every row; tenant-filtered reads; memory fetch = seed + own tenant; tests | `doc/governance/19_optimization_v1_controls.md` section 6; 0 mismatches (evidence note) | Campaign folders sit in shared `localOnly/general/inputs`; move to per-tenant storage |
| R6 | LLM provider keeps or trains on prompts; data leaves region | M / H | Aggregates only; temperature 0; prompt hash and artefacts kept | `legal_subprocessor_register.md` | Written terms, region pin, OpenRouter routing limits (LEG-04, LEG-06, Q-061) |
| R7 | Staff monitoring beyond what staff expect | M / L | No IP or user agent stored | `legal_notices_and_terms_drafts.md` section 3 | Issue notice (PRV-18, LEG-18) |
| R8 | Data kept too long | M / M | None in code | - | Retention by env var and deletion job (PRV-17, Q-022) |
| R9 | Account compromise exposes tenant data | L / H | pbkdf2_sha256 (310,000 iterations), hashed session tokens, 8-hour sessions, login failure limit | `platform_svc/.env.example`; evidence note | OIDC in cloud (Q-008) |
| R10 | Secrets leak | L / H | Only `*.env.example` tracked; no secret patterns in tracked files | `.gitignore` lines 5-8, 41-42; evidence note | Secrets manager in cloud |
| R11 | AI output wrong and applied | M / M | Human approval of exact plan hash; no platform write; code budget checks | `approvals` table; `doc/governance/19_...` section 5 | - (not a privacy risk; recorded for completeness) |

## 4. Residual risk (draft view)

With the pack being synthetic, residual risk for the V1 demo is **low**. For real client data, residual risk is **medium** until R1, R2, R3, R6 and R8 gaps are closed. Engineering recommends: no real client data until those five items are done and this DPIA is signed.

## 5. Privacy-by-design review (PRV-15)

| Data flow | Design doc | Privacy review recorded? |
|---|---|---|
| Strategy brief to plan | `doc/data/strategy_brief_refinement_v1.md` | No |
| Optimization campaign folder | `doc/data/optimization_campaign_folder_v1.md`; `doc/flowDetails/optimization_v1_flow.md` | No (controls in `doc/governance/19_...`) |
| Optimization memory | `doc/data/optimization_memory_v1.md` | No |
| Domain SLM learning extraction | `doc/governance/18_slm_learning_anonymisation.md` | Self-review only; human sign-off designed (`approval.json`) |

## 6. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | DPIA unsigned; DPO not named | PRV-14 Partially complete (draft) |
| 2 | No privacy review record per data flow | PRV-15 Incomplete |
| 3 | Mitigation gaps R1, R2, R3, R4, R6, R8 open | Blocks real data |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Data protection officer | | | |
| Product owner | | | |
| Security | | | |
