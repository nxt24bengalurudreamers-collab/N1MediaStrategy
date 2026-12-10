# tests (optimization)

Run from the repo root: `.venv\Scripts\python.exe -m pytest optimization_svc/tests -q -W ignore`.

`conftest.py` puts the source folders on `sys.path`, removes threshold variables from the environment (fixtures assume the documented defaults), and calls the platform test helper: one temporary SQLite file and object store, mock LLM, platform bootstrap.

| File | What it checks |
|---|---|
| `test_daily_file.py` | footer skipped and counted, duplicate rejected, missing column rejected, thousands separators and percent signs, blanks, encoding |
| `test_pivots.py` | pivot arithmetic on synthetic rows; pack totals equal the fixtures |
| `test_analysis.py` | pacing band edges, KPI index both directions, KPI actuals from config, quadrant table, tracking break, envelope clipping, viewability guardrail, window and horizon |
| `test_checks.py` | step size (with rounding allowance), tracking first, budget tolerance, grounding, warnings |
| `test_fixtures.py` | DS01 and DS02 lines, window, horizon, counts, guardrails equal the fixtures |
| `test_api.py` | platform login and upload, run to succeeded, summary row, 404 and environment scoping, pivots, chat to version 2, approval, Excel export, DS02 summary |

Dataset tests skip cleanly when the CH031 pack is not in `doc/data`.
