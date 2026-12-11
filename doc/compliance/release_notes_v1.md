# Release notes: V1 demo

Status: Draft (added 2026-12-11)
Checklist items covered: REL-02, DOC-10 (support)
Owner role: Product owner (approval), platform developer (content)

## 1. Version

| Item | Value | Evidence |
|---|---|---|
| Release name | V1 hackathon demo (CH031, NXT24 2026) | `doc/architecture/12_v1_demo_build_spec.md` |
| API version | `1.0.0-v1` (all three APIs) | `platform_svc/src/platform_svc/api/http.py` |
| Frontend package | `0.1.0` | `frontend_svc/package.json` |
| Branch at writing | `sd_v1` (not merged to `main`) | git status, 2026-12-11 |
| Git tag | None | `git tag` empty |
| Gate | Demo (synthetic data only) | `releaseChecklist/README.md` |

Proposal: tag the approved commit `v1.0.0-demo` once the product owner approves these notes.

## 2. Features present (verified in code on 2026-12-11)

**Platform**
- Sign-in with username and password; sessions with expiry; failed-login lockout.
- Two roles (`admin`, `end_user`); two demo tenants (Nike, Target); admin environment switch, audited.
- Upload with type and size checks and a PII scan that blocks identifiers.
- Admin tab: Analytics, AI Ops (LLM calls, errors, fallbacks), Governance (audit events, uploads and PII findings, approvals), Users (list, create).
- LLM adapters: mock, OpenRouter, Dentsu GPT-compatible gateway, AWS Bedrock, Google Vertex AI; retries and a labelled fallback.
- Audit trail (`audit_events`), LLM call records with prompt hash, trace links.

**Strategy (UC-1)**
- Upload any Excel media brief; every sheet read; brief profile and total budget read by code.
- Plan: 3 x 3 insertion order matrix (channel x funnel stage), justification per cell, line items, refined brief cells, memory used, projections, four layers.
- Code checks: matrix 100%, budget exact (0.5 tolerance), line items add to IO, total budget cell never changed.
- Chat: questions, or change requests that create a new version.
- Approval pop-up; Excel export with marked changed cells and AI sheets.

**Optimization (UC-2)**
- Select a campaign folder on the server; PII-flagged CSVs excluded and listed.
- One pivot per dimension (creative, device, geography); analysis to date (pacing, KPI index, viewability guardrail, code signal) in code.
- Model verdict, 5 to 10 reasoning lines, new remaining budget per line item; code reconciles and checks totals.
- Chat with new versions; approval adds an optimization memory row; Excel "optimized strategy" in brief layout.

**UI**
- Two-column workspace with stage strip, AI output with layer badges, projections in a separate dashed box, Review and approval chat, approval pop-up, Download Excel, 1 to 5 rating.
- Banner on every screen: synthetic demo data, AI proposes only, nothing sent to an ad platform.

## 3. Fixes in this release

Not tracked as separate items for V1 (first release). See `doc/progress/` notes for the build history.

## 4. Known issues

| # | Issue | Impact | Reference |
|---|---|---|---|
| 1 | `.xlsm` accepted; its cells are likely not PII-scanned (`_tabular_for_scan` reads `.xlsx` only) | Identifier could reach storage and the LLM | `platform_svc/doc/platform_shared_controls_reference.md` |
| 2 | Chat text is not scanned for personal data | Planner text goes to the LLM as typed | `frontend_svc/doc/user_guide_planner.md` |
| 3 | Plan schema and empty-layer check defined but not called | Four layers are present by construction but not validated | `platform_svc/doc/platform_shared_controls_reference.md` section 6 |
| 4 | No per-tenant AI kill switch | AI cannot be turned off for one tenant by an admin | `frontend_svc/doc/admin_guide.md` |
| 5 | No run cancel | Long runs must finish or fail | `frontend_svc/doc/accessibility_and_ux_review_v1.md` |
| 6 | Contrast failures (error alert 3.32:1, top-bar focus ring 1.42:1, input border 2.11:1) | Accessibility | same |
| 7 | No formula-injection escaping in Excel exports | Export safety | `doc/compliance/2026-12-11_evidence_db_and_code_checks.md` |
| 8 | No Content-Security-Policy or HSTS header | Web security | same |
| 9 | `llm_calls` has no token, cost or region fields | Cost and data-location tracking | same |
| 10 | `deployment/pipelines/smoke.sh` calls routes that V1 does not have (`/api/strategy/v1/requests`, `/api/<svc>/v1/health`) | Cloud smoke test would fail | `doc/compliance/release_change_management_and_hotfix.md` |
| 11 | Root `README.md` status table still says "Product code: Not started" | Misleading for new readers | `README.md` |
| 12 | Step-size guideline (`MAX_STEP_SIZE_PCT`) is a warning, not a block | Large shifts possible after approval | `optimization_svc/doc/optimization_model_card.md` |

## 5. Limitations

See `doc/compliance/docs_known_limitations_v1.md`.

## 6. Configuration needed

- Run `start.bat` once; it creates `.venv`, installs packages and writes each service `.env` from `.env.example` with generated demo passwords (`scripts/setup_local.ps1`).
- Per service `.env`: `DATABASE_URL`, `OBJECT_STORE_BASE_URI`, ports; `LLM_PROVIDER` and the matching provider variables in `strategy_svc/.env` and `optimization_svc/.env`; `CAMPAIGN_FOLDERS_ROOT` for optimization.
- Secrets (`LLM_API_KEY`, `OPENROUTER_API_KEY`, `SEED_PASSWORD_*`, `GCP_SERVICE_ACCOUNT_FILE`) go only in git-ignored `.env` files.
- Check with `.venv\Scripts\python.exe platform_svc\tools\check_environment.py` (secret values hidden).

## 7. Demo-only items

- Synthetic DV360 data and synthetic memory; no real client data.
- `AUTH_MODE=stub` (local accounts, no SSO or MFA).
- SQLite file `localOnly/control.db` and local file store `localOnly/`.
- Optimization reads folders from the server; no folder upload.
- The banner text is fixed for the demo.

## Gaps and open actions

1. Product owner approval of these notes and a git tag. Owner: product owner.
2. Fix list for the Pilot gate drawn from section 4. Owner: platform developer.
3. A checklist run folder for this release (REL-01): see `releaseChecklist/runs/`.
