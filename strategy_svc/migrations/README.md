# migrations (strategy)

Schema changes for the strategy tables. The platform applies every `*.sql` file in this folder at start-up, in name order, after the platform migrations (`platform_svc/src/platform_svc/db.py`). Each file runs once, and the applied version is recorded as `strategy_svc/<file stem>`.

## What is here

- `0001_strategy_v1.sql`: creates `strategy_brief_facts`, one row per strategy run with the summary of the parsed brief (dataset, advertiser, market, currency, objective, total budget, IO and line counts) and the full brief as JSON. The row references `runs` and `environments`, so it must run after the platform tables.

## Rules

- Dialect-neutral types only (TEXT, INTEGER, REAL, BOOLEAN). Statements end with `;` at the end of a line.
- Do not put a `;` inside a comment.
- Forward-only. Add a new numbered file for each change.
- Seed data does not go here (see `config/`).
