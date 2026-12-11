# Requirement traceability matrix: owner instructions and key decisions

Status: Draft (added 2026-12-11)
Checklist items covered: AUD-13 (requirement traceability; requested under the label AUD-12)
Owner role: Product owner (content); engineering lead (code and test links)

Rows: owner instructions I-38 to I-56 from `doc/00_project_instructions_log.md`, plus decisions that set a hard rule. Test names are `file::function`; all listed tests passed on 2026-12-11 (`doc/compliance/test_inventory_and_results_2026-12-11.md`). "no test" means no automated test was found.

## 1. Owner instructions I-38 to I-56

| ID | Instruction (short) | Doc that applies it | Code | Test |
|---|---|---|---|---|
| I-38 | Build V1 now | `doc/decisions/decision_log.md` D-028 | All four `*_svc` folders | Whole suite (106 pytest + 5 node) |
| I-39 | Two tabs plus admin-only Admin tab | `doc/architecture/12_v1_demo_build_spec.md` s.4 | `frontend_svc/src/App.jsx:15,53-54,152` | `tests/test_v1_e2e.py::test_end_user_cannot_open_admin` (API only); no UI test |
| I-40 | Strategy layout, stages, chat, approve pop-up, download after approval | spec s.4; `doc/flowDetails/strategy_run_flow.md` | `frontend_svc/src/components/ApproveModal.jsx`, `HitlPanel.jsx`; `platform_svc/src/platform_svc/services/plan_runs.py:439-516` | `strategy_svc/tests/test_strategy_api.py::test_export_is_gated_until_approval_then_has_n_plus_2_sheets`; no UI test |
| I-41 | Brief as input; demo use cases configured | spec s.6; D-037 | `platform_svc/config/demo_use_cases.json`; `platform_svc/src/platform_svc/services/usecases.py` | `strategy_svc/tests/test_strategy_api.py::test_full_run_on_ds01_succeeds`, `::test_full_run_on_ds02_succeeds_with_the_beauty_memory` |
| I-42 | Optimization from one file, pivots, HITL chat (superseded by I-53, I-59) | spec s.7; D-036 superseded by D-076 | `optimization_svc/src/optimization_svc/analytics/pivots.py` | `optimization_svc/tests/test_pivots_and_analysis.py::test_each_dimension_has_its_own_pivot_and_all_reconcile` |
| I-43 | Storage configurable (local folder or S3; SQLite or Postgres) | spec s.3; D-031 | `platform_svc/src/platform_svc/common/store.py`; `common/settings.py` (`OBJECT_STORE_BASE_URI`, `DATABASE_URL`) | Local store and SQLite exercised by every API test; **no test** for S3 or PostgreSQL |
| I-44 | Isolated client environments; admin switch; roles; users in a table | spec s.5, s.8; D-030, D-034 | `platform_svc/src/platform_svc/services/auth.py`; `api/routes_platform.py:61-68` | `tests/test_v1_e2e.py::test_login_and_environment_scope`, `::test_admin_switch_and_admin_panel`, `::test_cross_environment_runs_are_hidden`; `optimization_svc/tests/test_optimization_api.py::test_another_environment_cannot_read_the_run` |
| I-45 | Compliance, PII, traceability, observability in the build | spec s.9; `doc/governance/19_optimization_v1_controls.md` | `platform_svc/src/platform_svc/services/pii.py`, `audit.py`, `trace.py` | `tests/test_v1_e2e.py::test_pii_upload_is_blocked_and_audited`; `platform_svc/tests/test_platform.py::test_pii_rules_flag_contact_data_not_ids`; `optimization_svc/tests/test_optimization_api.py::test_trace_and_audit_cover_the_run` |
| I-46 | Follow team conventions for LLM config, failover, storage, DB and front end | `doc/architecture/05_ai_agent_and_llm_layer.md` | `platform_svc/src/platform_svc/llm/core.py` | `platform_svc/tests/test_platform.py::test_transient_errors_retry_then_fail`, `::test_fallback_answer_is_labelled` |
| I-47 | Dentsu name canonical (`dentsu_gpt`) | D-032, D-044 | `platform_svc/src/platform_svc/llm/dentsu.py` | `platform_svc/tests/test_platform.py::test_dentsu_request_shape`, `::test_dentsu_reports_missing_configuration` |
| I-48 | OpenRouter adapter alongside others | D-047, D-048; `doc/flowDetails/llm_adapter_failover_flow.md` | `platform_svc/src/platform_svc/llm/openrouter.py` | `platform_svc/tests/test_openrouter.py` (11 tests) |
| I-49 | Versioned PostgreSQL database; Dockerfiles | `doc/deployment/13_database_and_container_images.md`; D-049, D-050 | `deployment/db/create_database.ps1`; `*_svc/Dockerfile` | `platform_svc/tests/test_platform.py::test_migrations_are_idempotent` (SQLite only); **no test** for the PostgreSQL script or images |
| I-50 | Approval of adapter and DB docs | `doc/00_project_instructions_log.md` | — | no test (process record) |
| I-51 | Rename "Human in the loop" to "Review and approval" | instruction log | `frontend_svc/src/components/HitlPanel.jsx:51` | **no test** |
| I-52 | Key variable `OpenRouter_APIkey` | D-051 | `platform_svc/src/platform_svc/common/settings.py:58` | `platform_svc/tests/test_openrouter.py::test_key_is_read_from_the_openrouter_apikey_variable` |
| I-53 | Campaign folder input, one DataFrame per CSV, IDs traced | `doc/data/optimization_campaign_folder_v1.md`; D-052 to D-056 | `optimization_svc/src/optimization_svc/ingest/campaign_folder.py`; `api/routes.py` | `optimization_svc/tests/test_campaign_folder.py` (6 tests) |
| I-54 | OpenRouter for all LLM calls | D-058 | `strategy_svc/.env.example`, `optimization_svc/.env.example` (`LLM_PROVIDER=openrouter`) | `platform_svc/tests/test_openrouter.py::test_openrouter_request_shape`; live call recorded only in `doc/progress/2026-12-11_progress.md` |
| I-55 | Theme; 70/30 layout | D-057 | `frontend_svc/src/styles/app.css:239` | **no test** |
| I-56 | Strategy brief refinement: worksheets to DataFrames, playbook, 50-row memory, 3x3 matrix, line items, N+2 sheets | `doc/data/strategy_brief_refinement_v1.md`; D-060 to D-065 | `strategy_svc/src/strategy_svc/` | `strategy_svc/tests/test_strategy_units.py::test_every_worksheet_becomes_one_data_frame`, `::test_playbook_is_read_whole`, `::test_memory_has_50_campaigns_and_fetches_by_domain`, `::test_workbook_has_the_brief_sheets_plus_two`; `tests/test_v1_e2e.py::test_strategy_flow_ds01_to_excel` |

## 2. Key decisions with a hard rule

| Decision | Rule | Code | Test |
|---|---|---|---|
| D-032, D-044 | Adapter chosen by `LLM_PROVIDER` per container | `platform_svc/src/platform_svc/llm/core.py:49-65` | `platform_svc/tests/test_openrouter.py::test_openrouter_is_a_known_provider` |
| D-033 | Four layers per plan | `plan_runs.py:162-167` | `optimization_svc/tests/test_optimization_api.py::test_plan_has_the_four_major_blocks`; no strategy test asserts four layers |
| D-035, D-055 | PII scan blocks upload; flagged CSV excluded | `routes_platform.py:129-153`; `campaign_folder.py` | `optimization_svc/tests/test_campaign_folder.py::test_pii_scan_flags_contact_data_and_passes_clean_files`, `::test_load_frames_never_reads_an_excluded_file`; `platform_svc/tests/test_platform.py::test_pii_fixture_is_blocked_and_clean_sample_passes` |
| D-038 | Export only after approval | `plan_runs.py:505-510` | `strategy_svc/tests/test_strategy_api.py::test_export_is_gated_until_approval_then_has_n_plus_2_sheets` |
| D-054 | Trace by ID (`trace_links`) | `platform_svc/src/platform_svc/services/trace.py` | `optimization_svc/tests/test_optimization_api.py::test_trace_and_audit_cover_the_run` |
| D-059 | Code sets the money | `strategy_svc/.../plan.py:163-200`; `optimization_svc/.../proposal.py:145-185` | `strategy_svc/tests/test_strategy_units.py::test_money_helpers_add_up_exactly`; `optimization_svc/tests/test_proposal_and_memory.py::test_code_rescales_a_model_allocation_that_misses_the_remaining_budget` |
| D-064 | Output workbook = brief edited in place + 2 sheets | `strategy_svc/src/strategy_svc/export/excel.py` | `strategy_svc/tests/test_strategy_units.py::test_workbook_has_the_brief_sheets_plus_two` |
| D-065 | Total budget cell cannot change | `plan.py:376-378` | `strategy_svc/tests/test_strategy_units.py::test_changing_the_total_budget_cell_is_blocked` |
| D-077 | One pivot per dimension | `optimization_svc/src/optimization_svc/analytics/pivots.py` | `optimization_svc/tests/test_pivots_and_analysis.py::test_each_dimension_has_its_own_pivot_and_all_reconcile` |
| D-079 | Memory: one row per approved run; tenant-scoped fetch | `optimization_svc/src/optimization_svc/services/memory.py:71-74,117` | `optimization_svc/tests/test_proposal_and_memory.py::test_an_approved_plan_adds_one_memory_row`, `::test_memory_fetch_never_reads_another_environment` |
| D-080 | Model contract `optimization.v3` | `proposal.py:20-40,56-110` | `optimization_svc/tests/test_proposal_and_memory.py::test_contract_errors_are_reported_for_repair` |
| D-081 | Code signal for the verdict | `optimization_svc/src/optimization_svc/analytics/pacing.py` | `optimization_svc/tests/test_pivots_and_analysis.py::test_guardrail_failure_drives_the_code_signal` |
| D-083 | Step size is a warning, not blocking | `proposal.py:226-228` | **no test** |
| D-086 to D-089 | SLM allow-list, scrub, group gate, approval gate | `finetuningLangModel_svc/src/slm_finetune/` | `finetuningLangModel_svc/tests/` (12 tests) |
| CLAUDE.md hard rule | AI never writes to a live media platform | no platform client in code | **no test** (code search only) |

## Gaps and open actions

1. No UI tests: I-39, I-40, I-51, I-55 have no automated check.
2. No test for S3 storage, PostgreSQL, Dockerfiles or the no-write-back rule.
3. No strategy test asserts four stored layers; no test for the step-size warning.
4. Instructions I-01 to I-37 and I-57 to I-61 are not in this matrix.
5. The matrix is manual; it goes stale when tests are renamed.
