# Documentation Layout Convention

Status: **Adopted 2026-12-10.** Applies to every document in `doc/` and each container folder.

## Rules

1. **Default is flat.** Feature design docs and their flowcharts sit directly in the topic folder under `doc/` (for example `doc/architecture/`, `doc/data/`, `doc/api/`, `doc/governance/`).
2. **Flow descriptions** live in `doc/flowDetails/`. Each user flow has one short `.md` and one linked `.drawio`.
3. **One flowchart per flow.** Never put unrelated flows on separate pages of one file.
4. **Index every document.** `doc/DOC_INDEX.csv` (columns `heading,description,relative_path`) lists every document. Add, change or remove its row in the same change as the document.
5. **Name by topic.** Lowercase snake_case, numbered prefix for reading order (`07_data_model_erd.md`). Flow files use `<flow>_flow.drawio`.
6. **Incidents and one-off analyses** go in `doc/incidentAnalysis/` as flat, date-prefixed files (`YYYY-MM-DD_<slug>.md`). Each has a status line: `Open`, `Closed` or `Plan only`. Closed records are not edited later.
7. **Decisions** are logged in `doc/decisions/decision_log.md`, not in separate files, until the log grows past about 40 rows.
8. **Progress notes** go in `doc/progress/YYYY-MM-DD_progress.md`.
9. **Container docs.** A container may keep a short `README.md` at its root. Detailed docs stay in `doc/`, so there is one place to look.

## Checklist before adding a document

1. Is it the current design of a topic? Put it in its topic folder under `doc/`.
2. Is it about one event, incident or one-off analysis? Put it in `doc/incidentAnalysis/` with a date prefix.
3. Does it describe a user flow? Add `doc/flowDetails/<flow>.md` and `<flow>_flow.drawio`.
4. Are relative links correct?
5. Is the row in `DOC_INDEX.csv` added, updated or removed?
6. Does it introduce a decision? Add a row to `decision_log.md`.
7. Does it come from a product-owner instruction? Add it to `00_project_instructions_log.md`.

## Current state (2026-12-10)

See `DOC_INDEX.csv` for the authoritative list.
