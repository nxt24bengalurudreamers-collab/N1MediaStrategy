# strategy_svc: UC-1 Strategy

The strategy use case of the V1 demo. A planner uploads a client media brief (IO workbook). The service parses it, asks the model for a channel split and line-item plan, checks the result in code, and keeps each plan as a version. The planner can ask questions or request a change in chat. After approval, the service writes the Excel plan.

- API: `/api/strategy/v1/*` on port 8101 (`STRATEGY_PORT`). Start with `scripts/run_service.py strategy_svc` or `start.bat`. Entry point: `strategy_svc.main:app`.
- Shared run engine (stages, versions, chat, approval, export routes): `platform_svc/src/platform_svc/plan_runs.py`.
- Flow: `doc/flowDetails/strategy_run_flow.md` and `.drawio`.

## Folders

| Folder | What it holds |
|---|---|
| `src/strategy_svc/` | The Python package: `main.py` (app), `api/`, `services/`, `ingest/`, `models/`, `export/` |
| `config/` | `channel_mix_priors.json`, the demo channel-mix priors |
| `prompts/` | `strategy_plan.md` and `strategy_chat.md` (`strategy.v1`) |
| `migrations/` | `0001_strategy_v1.sql`, the `strategy_brief_facts` table |
| `fixtures/` | Expected DS01 and DS02 numbers and the guardrail statuses |
| `tests/` | pytest tests for checks, the responder, the brief facts table and the API |
| `tools/` | `smoke_strategy.py`, a command-line run against a live stack |

## Rules

- Strategy imports only `platform_svc`. It never imports `optimization_svc`.
- The model returns the plan body only. Code adds the envelope, the observed and analysed layers, and the checks.
- AI never writes to an ad platform. Approval is recorded by the platform.

## Status

V1 implemented. The offline responder (`LLM_PROVIDER=mock`) is the default. Test with `.venv\Scripts\python.exe -m pytest strategy_svc/tests -q -W ignore` from the repository root.
