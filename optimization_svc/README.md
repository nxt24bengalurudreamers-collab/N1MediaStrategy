# optimization_svc: UC-2 Optimization (V1 demo)

Serves `/api/optimization/v1/*` (see `doc/api/09_api_contract.md`). One DV360 Standard Daily Line Item file is uploaded through `platform_svc`, then this service:

1. parses the file and builds three pivot tables (line item, day, channel);
2. runs the code analysis: pacing %, KPI index, quadrant, tracking break, horizon envelope, viewability guardrail;
3. asks the LLM for actions inside the envelope (offline `mock` responder by default);
4. checks the plan in code (grounding, tracking first, step size, budget) and saves it as a versioned plan;
5. takes chat requests that can regenerate the plan, and exports an Excel plan after human approval.

Flow: `doc/flowDetails/optimization_run_flow.md` and `doc/flowDetails/optimization_run_flow.drawio`.

## Layout

| Path | Contents |
|---|---|
| `src/optimization_svc/main.py` | FastAPI app (`optimization_svc.main:app`) |
| `src/optimization_svc/api/` | Run routes from `platform_svc`, plus pivots and analysis-summary reads |
| `src/optimization_svc/models/` | Constants and the analysis window and horizon types (no I/O) |
| `src/optimization_svc/ingest/` | DV360 daily file parser and the reference brief loader |
| `src/optimization_svc/analytics/` | Pivots, and the analysis rules (pacing, KPI index, quadrant, envelope, guardrail) |
| `src/optimization_svc/services/` | Pipeline, chat, plan assembly, code checks, LLM payload, offline responder |
| `src/optimization_svc/export/` | Excel workbook of the approved plan |
| `config/` | `kpi_definitions.json` (KPI names, formulas, source columns) |
| `prompts/` | Plan and chat prompts (`optimization_plan.md`, `optimization_chat.md`) |
| `migrations/` | `0001_optimization_v1.sql` (run summary table) |
| `fixtures/` | Expected results for DS01 and DS02 |
| `tools/` | `smoke_optimization.py`, a CLI run against a live stack |
| `tests/` | pytest suite |

## Rules

- Imports only `platform_svc`. Never imports `strategy_svc`.
- All arithmetic is done in code. The model reads the results and proposes actions; it never writes to an ad platform.
- Thresholds and identifiers come from environment variables (`platform_svc/src/platform_svc/settings.py`) or from `config/`.

## Commands

From the repository root:

```
.venv\Scripts\python.exe scripts\run_service.py optimization_svc
.venv\Scripts\python.exe -m pytest optimization_svc/tests -q -W ignore
.venv\Scripts\python.exe optimization_svc\tools\smoke_optimization.py
```

## Status

Implemented for the V1 demo (instruction I-38). Product-owner review of the documents is still open.
