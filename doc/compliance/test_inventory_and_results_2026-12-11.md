# Test inventory and results (2026-12-11)

Status: Draft (added 2026-12-11)
Checklist items covered: TST-01 to TST-06, TST-09 (supports TST-07, TST-08)
Owner role: QA lead / engineering lead

## 1. Test run

| Item | Value |
|---|---|
| When | 2026-12-11, 05:28:50 to 05:29:24 IST (pytest); node test about 05:29:40 IST |
| Branch | `sd_v1` (working tree with uncommitted changes from a parallel session) |
| Python | `.venv\Scripts\python.exe` (pytest 9.2.0); `venv_medstrtgoptmztn` has no pytest |
| Commands (from repo root) | `python -m pytest <folder> -q -W ignore -p no:cacheprovider` for each of `platform_svc/tests`, `strategy_svc/tests`, `optimization_svc/tests`, `finetuningLangModel_svc/tests`, `tests`; then `node --test frontend_svc/tests/format.test.mjs` |
| Side effects | Tests use a temporary SQLite file and object store and the mock LLM (`platform_svc/src/platform_svc/testing.py:27-43`). `git status` was identical before and after the run, apart from the new `doc/compliance/` folder |
| Data | Synthetic CH031 pack under `localOnly/` (git-ignored, present on this machine) |

| Suite | Passed | Failed | Skipped | Time |
|---|---|---|---|---|
| `platform_svc/tests` | 28 | 0 | 0 | 1.37 s |
| `strategy_svc/tests` | 23 | 0 | 0 | 3.26 s |
| `optimization_svc/tests` | 33 | 0 | 0 | 3.56 s |
| `finetuningLangModel_svc/tests` | 12 | 0 | 0 | 7.10 s |
| `tests` (cross-service end to end) | 10 | 0 | 0 | 6.00 s |
| `frontend_svc/tests/format.test.mjs` (node 24) | 5 | 0 | 0 | 0.12 s |
| **Total** | **111** | **0** | **0** | |

Note: `node --test frontend_svc/tests` (folder argument) fails on node 24 with "Cannot find module"; the file argument used by `frontend_svc/package.json` (`npm test`) works.

## 2. Inventory

| File | Tests (cases) | What it covers | TST IDs |
|---|---|---|---|
| `platform_svc/tests/test_openrouter.py` | 11 (17) | OpenRouter request shape, key variable, missing config, HTTP error mapping, timeout, served model recorded, 503 retry then labelled fallback | TST-02, TST-06 |
| `platform_svc/tests/test_platform.py` | 11 | Dentsu, Vertex AI, Bedrock request shapes; missing config; retries; fallback label; PII rules and fixture; migrations idempotent; health and login | TST-01, TST-02, TST-04 |
| `strategy_svc/tests/test_strategy_api.py` | 6 | Health; full run DS01 and DS02; chat question vs change (v1 vs v2); export gated until approval, N+2 sheets; error envelope | TST-02, TST-03, TST-04 |
| `strategy_svc/tests/test_strategy_units.py` | 17 | Worksheet to DataFrame; unsupported format refused; profile labels; playbook whole; memory 50 rows; money helpers exact; total budget cell blocked; unknown cells dropped; missing line items; N+2 workbook; planner totals exact; matrix not 100 sent back | TST-01, TST-06, TST-08 |
| `optimization_svc/tests/test_campaign_folder.py` | 6 | Footer rows dropped; file without date; PII scan; answer-key folders skipped; manifest hashes; excluded file never read | TST-01, TST-06, TST-07 |
| `optimization_svc/tests/test_optimization_api.py` | 8 | Folder list; run through every stage; four major blocks; pivot, analysis, memory endpoints; chat v1/v2; approval adds memory and exports; trace and audit; other environment cannot read | TST-02, TST-03, TST-09 |
| `optimization_svc/tests/test_pivots_and_analysis.py` | 10 | Text to numbers; KPI index rule; KPI name mapping; one pivot per dimension reconciles; KPI only when columns exist; pacing and remaining budget; line-item KPIs; guardrail drives code signal; funnel stage; highlights | TST-01, TST-08 |
| `optimization_svc/tests/test_proposal_and_memory.py` | 9 | Memory seed 50 rows; mock body within budget; rescale to remaining budget; reconcile keeps cuts; strict verdict check; contract errors; divergent verdict warning; memory row on approval; memory tenant isolation | TST-01, TST-08, TST-09 |
| `finetuningLangModel_svc/tests/` (4 files) | 12 | SLM dataset allow-list, brand scrub, leak check, group gate, approval gate | TST-07 (SLM path) |
| `tests/test_v1_e2e.py` | 10 | Login and scope; wrong password; strategy flow to Excel; PII upload blocked and audited; answer key rejected; optimization flow; cross-environment runs hidden; admin switch and panel; end user blocked from admin; error envelope | TST-03, TST-04, TST-06, TST-07, TST-09 |
| `frontend_svc/tests/format.test.mjs` | 5 | Number, percent and label formatting helpers | TST-01 (UI helpers) |

## 3. Status by checklist item

| ID | Status | Reason |
|---|---|---|
| TST-01 Unit tests for calculations | Partially complete | KPI maths, pivots, budget normalisation, reconcile and guardrail signal are tested. Coverage not measured (`pytest-cov` not installed); no agreed threshold |
| TST-02 Integration tests with mock LLM | Complete (local) | Each service runs end to end with `LLM_PROVIDER=mock`; all pass |
| TST-03 End-to-end flow tests | Partially complete | Upload, run, chat, approve, export pass at API level for both flows; no browser test |
| TST-04 API contract tests | Partially complete | Error envelope and status codes asserted; no check of responses against `doc/api/09_api_contract.md` or OpenAPI |
| TST-05 Tests gate every merge | Partially complete | `.github/workflows/ci.yml` runs `deployment/pipelines/test.sh` on pull requests. But: `test.sh` needs `deployment/scripts/pack_checks.py`, which does not exist, so the gate fails closed; it does not run `tests/` or `finetuningLangModel_svc/tests`; strategy and e2e tests skip when the git-ignored `localOnly/` pack is absent (`strategy_svc/tests/test_strategy_api.py:17`, `tests/test_v1_e2e.py:21`). Branch protection Not verified |
| TST-06 Negative and edge cases | Partially complete | Covered: unsupported format, answer-key path, missing line items, matrix not 100, footer rows, missing date column, wrong password. Not covered: empty file, very large sheet, missing columns in brief, zero budget, odd dates |
| TST-09 Tenant isolation tests | Partially complete | Runs, plans, trace and memory are refused across environments. Not tested: object-store file paths across tenants, prompts containing another tenant's data, admin users list scope |

## Gaps and open actions

1. Add `pack_checks.py` or change the gate; run `tests/` and the SLM tests in CI; provide the synthetic pack to CI so dataset tests do not skip.
2. Add coverage measurement and agree a threshold.
3. Add contract tests against the API document, browser tests for the two flows, and the missing edge cases.
4. Tests calling the real provider are not automated; the only live check is in `doc/progress/2026-12-11_progress.md`.
