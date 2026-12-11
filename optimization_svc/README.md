# optimization_svc: optimization v1 (programmatic mid-flight optimization)

Serves `/api/optimization/v1/*` (catalogue `doc/api/09_api_contract.md`, samples `doc/api/api_payload_samples_v1.md`). Design: `doc/data/optimization_v1_pipeline.md`. Flows: `doc/flowDetails/optimization_v1_flow.md`, `doc/flowDetails/optimization_v1_review_memory_flow.md`. Controls: `doc/governance/19_optimization_v1_controls.md`.

A planner selects a campaign folder (finalized media brief, SDF insertion orders and line items, creative, device and geography CSVs). This service:

1. reads every file into a DataFrame (PII-flagged files excluded) and builds **one pivot per dimension** with its KPIs (no cross-dimension merge);
2. computes the **analysis to date** in code: budget, spend, remaining, pacing by campaign, insertion order, funnel stage and line item; KPI index against the brief targets (to date and trailing 3 days); guardrails; what works; a code signal;
3. loads the **playbook** and the **historical optimization memory** of the same domain (own environment + 50 synthetic seed rows);
4. asks the LLM for the analysis narrative, the **verdict** (very necessary / can optimize / no need), **5–10 lines of reasoning** and the **new remaining budget per line item**; code checks, repairs once, reconciles and totals;
5. serves the review chat (explain or regenerate a version), approval (adds **one memory row**) and the **optimized strategy file** (Excel in the brief layout).

## Layout

| Path | Contents |
|---|---|
| `src/optimization_svc/main.py` | FastAPI app (`optimization_svc.main:app`) |
| `src/optimization_svc/config.py` | Optimization settings from environment variables |
| `src/optimization_svc/api/routes.py` | Run routes (from `platform_svc`), campaign folders, pivots, analysis, trace, memory, `on_approved` |
| `src/optimization_svc/ingest/campaign_folder.py` | Folder listing, manifest, CSV reader (DV360 footer cut), PII scan, SDF settings |
| `src/optimization_svc/analytics/` | `kpis.py` (KPI arithmetic), `pivots.py` (dimension, line item, day pivots, highlights), `pacing.py` (analysis to date, code signal) |
| `src/optimization_svc/services/` | `pipeline.py`, `proposal.py` (contract, checks, assembly), `payload.py`, `chat.py`, `memory.py`, `mock_responder.py` |
| `src/optimization_svc/export/excel.py` | Optimized strategy workbook |
| `config/pivot_kpis_v1.json` | KPI formulas, column names, brief KPI aliases |
| `data/optimization_memory_seed_v1.csv` | 50 synthetic memory rows (built by `tools/build_optimization_memory.py`) |
| `prompts/` | `optimization_plan.md`, `optimization_chat.md` (`optimization.v3`) |
| `migrations/` | `0001` run summary (legacy), `0002` inputs, files, KPI tables, `0003` analysis and memory |
| `tests/` | pytest suite (pivots, analysis, contract, memory, API flow) |

## Rules

- Imports only `platform_svc`. Never imports `strategy_svc`.
- All arithmetic is done in code. The model proposes; it never writes to an ad platform. A human approves every plan.
- Thresholds, file patterns and models come from environment variables (`config.py`, `platform_svc` settings).

## Commands

From the repository root:

```
.venv\Scripts\python.exe scripts\run_service.py optimization_svc
.venv\Scripts\python.exe -m pytest optimization_svc/tests -q
.venv\Scripts\python.exe optimization_svc\tools\build_optimization_memory.py
```
