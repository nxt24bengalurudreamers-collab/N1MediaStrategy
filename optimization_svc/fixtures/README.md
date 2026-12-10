# fixtures (optimization)

`ds01_daily_summary.json` and `ds02_daily_summary.json`: expected results for the CH031 DS01 and DS02 packs with the default window (15 days) and default horizon (15 days). Each holds the daily file facts, the pivot row counts and totals, the analysis window and horizon, the campaign remaining, the quadrant counts, and per line: pacing % (2 dp), pace status, KPI index, KPI status, quadrant and tracking break. It also holds the guardrail results.

DS02's horizon is requested as 15 days but capped at the flight end, so the effective horizon is 10 days (`window.horizon_days_requested` shows the request).

Read by `tests/test_fixtures.py` and `tests/test_pivots.py`. The files were generated from the V1 analysis code and match the results recorded before the refactor. Change them only after a deliberate change to the analysis rules, with a decision log entry.
