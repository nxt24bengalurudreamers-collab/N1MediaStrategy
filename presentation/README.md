# Presentation reference files

Copies for quick reference when presenting. The originals stay where the services read them; edit those, not
these, and copy again if they change.

| File | What it is | Original (read by) |
|---|---|---|
| `historical_memory_v1.xlsx` | Strategy historical memory: past campaigns and their learnings, used to ground the proposed split | `strategy_svc/data/historical_memory_v1.xlsx` (`STRATEGY_MEMORY_FILE`) |
| `optimization_memory_seed_v1.csv` | Optimization historical memory: past situations, verdicts and actions taken | `optimization_svc/data/optimization_memory_seed_v1.csv` (`OPTIMIZATION_MEMORY_SEED_FILE`), loaded into the database table `optimization_memory`; approvals add rows there |
| `Media_Strategy_and_Optimization_Playbook_v2.pptx` | The playbook both services pass to the model | `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx` (`STRATEGY_PLAYBOOK_FILE`, `OPTIMIZATION_PLAYBOOK_FILE`) |

Copied on 2026-12-11. At that time the `optimization_memory` table held only the 50 seed rows, the same as the CSV.

## Uniqueness slides (`uniqueness/`)

| File | What it is |
|---|---|
| `01_privacy_pii_legal_compliance.png` | Slide image: PII, data privacy, legal, compliance |
| `02_data_security_cyber_security.png` | Slide image: identity, data security, AI and application security, cyber |
| `judge_questions_and_answer_hints.xlsx` | 20 likely judge questions with answer hints; 16 presentation sections; usage-quota proposal |

Generated 2026-12-11. Green dot = built in V1; amber ring = designed, next release.

