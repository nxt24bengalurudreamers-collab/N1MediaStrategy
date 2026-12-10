# migrations (optimization)

`0001_optimization_v1.sql` creates `optimization_run_summary`: one row per optimization run, keyed by `run_id` (references `runs`), with the environment, the analysis dates and days, the effective horizon days, the line item count, the quadrant counts (JSON text), the campaign remaining and the tracking-break count.

The platform bootstrap applies it with the other migrations. The version name is `optimization_svc/0001_optimization_v1`. Statements are split on the terminator at the end of each statement line. Types are dialect-neutral (TEXT, INTEGER, REAL).

The row is written by `services/pipeline.py` right after the analysis stage, and read by `GET .../runs/{run_id}/analysis-summary`.
