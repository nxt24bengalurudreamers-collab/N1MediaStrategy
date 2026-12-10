# optimization_svc/src

The Python package `optimization_svc`. Put this folder on `sys.path` (the tests and `scripts/run_service.py` do this).

Subpackages: `api`, `models`, `ingest`, `analytics`, `services`, `export`. Each has its own README. `main.py` builds the app.

Dependency direction: `api` and `services` depend on `analytics`, `ingest`, `models` and `export`. `models` depends on nothing in the service. The package imports only `platform_svc` (common helpers, settings, database, LLM adapters, plan run engine, brief parser, Excel helper).

Status: Implemented (V1 demo).
