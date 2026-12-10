# api

`routes.py` builds the optimization router with `platform_svc.plan_runs.build_router` (service `optimization`, the stage list, the pipeline, the chat handler, the Excel writer and `prepare_params`). Shared routes: create run, list runs, run status, plan (by version), versions, chat, approval preview, approval, export.

Two routes are added here:

- `GET /api/optimization/v1/runs/{run_id}/pivots`: the pivot tables recorded for the run.
- `GET /api/optimization/v1/runs/{run_id}/analysis-summary`: the summary row written after the analysis stage. Returns 404 `NOT_FOUND` when the run has none.

Both read only the caller's active environment.
