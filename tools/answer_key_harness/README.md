# answer_key_harness

Test-only harness that compares product outputs with the CH031 answer key (`_answer_key/daily_line_item_truth.csv`, `scenario_key.csv`). Decision D-017: the product never reads the answer key.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- The comparison script for pacing, KPI index, quadrant and budget-sum checks
- Tolerance settings used for each check (as in `doc/data/08_dataset_contract_dv360.md` section 6)
- Result writer that fills the test-results table (`platform.test_runs`) in test environments only

## What does not go here

- Any import from `frontend_svc`, `platform_svc`, `strategy_svc` or `optimization_svc` runtime code
- A copy of the answer key (point the harness at the pack location via an environment variable)

## Related

- `doc/data/08_dataset_contract_dv360.md`
- `doc/governance/15_testing_validation_feedback_loop.md`
