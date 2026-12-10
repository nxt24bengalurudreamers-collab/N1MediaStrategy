# strategy_svc/src

The Python source of the strategy service. The package is `strategy_svc/` inside this folder, so imports use `strategy_svc.*`.

## Layout

| Module | What it does |
|---|---|
| `strategy_svc/main.py` | Builds the FastAPI app. Importing it has no side effects. |
| `strategy_svc/api/routes.py` | The run router from `platform_svc.plan_runs`, plus `GET /runs/{run_id}/brief-facts`. |
| `strategy_svc/ingest/brief_reader.py` | Reads the stored upload, parses it with `platform_svc.brief.parse_brief`, writes the `strategy_brief_facts` row. |
| `strategy_svc/models/` | `constants.py` (service name, prompt version, stage names, channels, tolerance) and `brief_facts.py` (the brief snapshot). No I/O. |
| `strategy_svc/services/facts.py` | Observed and analysed layers, and the reference block, built by code. |
| `strategy_svc/services/payload.py` | The payloads sent to the model, and prompt loading. |
| `strategy_svc/services/mock_responder.py` | The deterministic offline responder used when `LLM_PROVIDER=mock`. |
| `strategy_svc/services/assembly.py` | Builds the full plan document from the model body, then checks it against the plan schema. |
| `strategy_svc/services/checks.py` | Budget, flight dates, identifiers and shares, checked in code. |
| `strategy_svc/services/pipeline.py` | The run pipeline: extracting text, calling the LLM, parsing (one repair retry), validating, saving. |
| `strategy_svc/services/chat.py` | One chat turn: an answer, or a regenerated plan version. |
| `strategy_svc/export/excel.py` | The Excel plan writer, built with `platform_svc.plan_export`. |

## Rules

- Strategy imports only `platform_svc`. It never imports `optimization_svc`.
- Model names, thresholds and budgets come from settings or config files, not from code.
