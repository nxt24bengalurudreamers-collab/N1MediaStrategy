# Claude Code Bootstrap Policy — Media Strategy & Optimization Engine

Read these before any planning, analysis or code edit, in this order:

1. `doc/00_project_instructions_log.md` — every instruction given by the product owner. Treat as binding.
2. `doc/DOC_INDEX.csv` — find the rows that match your topic, then open those files.
3. `doc/DOCUMENTATION_LAYOUT.md` — where new documents go and how they are named.

## Current phase

**Phase 1 — Documentation-first alignment (80% design).** No product code may be written until the product owner says "start" and approves the documented contract. See `doc/02_development_philosophy_and_phases.md`.

## Documentation-driven development (strict)

Documentation is the approved design contract for all builds and corrections.

Before modifying product code for a feature, bug fix, behavioural correction or pipeline change:

1. Find and read the relevant documentation.
2. If documentation is missing, create it. If it is stale, update it first.
3. Document intended behaviour, decision gates, data and persistence boundaries, API and UI interactions, error exits, and downstream handoffs, so a developer can follow the flow without reading code.
4. Prefer a draw.io flowchart for workflows, pipelines and cross-service interactions. Markdown for everything else.
5. Present the new or changed documents to the product owner and get explicit approval **before** the matching code change.

After approval, implement exactly the approved documentation. If the implementation must diverge, update the document first and request fresh approval.

## Flowchart standard (draw.io)

Every `.drawio` diagram must:

1. Use short, action-oriented node labels. No paragraphs inside a node.
2. Show an explicit start, a successful end, error exits, and every decision gate as a diamond with labelled Yes/No edges.
3. Name the UI action, API route and method, service boundary, request and response fields, and the caller-visible error shape at each API handoff.
4. Show each persistence boundary: database, schema, table, what is written or read, and who owns it.
5. Show asynchronous boundaries: queueing, background work, retries, timeouts, pause and stop.
6. Separate LLM provider and model branches visually; show adapter selection from environment configuration, fallback and failure behaviour.
7. Include a legend and label elements `Implemented`, `Planned` or `External` when not obvious.
8. Keep one flow per `.drawio` file. Link it from its companion Markdown.

## Four-layer AI output (must hold for every AI proposal)

Every AI output is stored and displayed as four layers, never fewer:

1. **Observed** — the data and facts the model saw (with dataset version, row ids, and dates).
2. **Analysed** — the calculations and comparisons performed (KPI index, pacing %, quadrant, etc.).
3. **Proposed** — the recommendation, with its numbers and the constraints it respects.
4. **Justified (why)** — the reasoning from observed and analysed to proposed, the assumptions (labelled), confidence, risks, and what would change the answer.

Observed performance and projected outcomes must always be shown separately.

## Hard rules

- AI never writes to a live media platform. Every change needs a human approval recorded in `approvals`.
- Allocations must stay within the supplied budget and constraints.
- Configuration lives in environment variables. Do not hard-code model names, thresholds, budgets, endpoints or secrets.
- Never commit secrets, `.env` files with real values, or client data.
- Personal data: no direct identifiers in prompts. Aggregate and mask before any LLM call.
- The **Dentsu** name is canonical for the Dentsu GPT-compatible API. Do not rename it in docs, config or code.
- Never mention, in any file in this repository, that another repository was used as inspiration.

## Documentation layout and index (strict)

- Feature docs live flat in `doc/` or their topic folder. One `.drawio` per flow.
- Flow descriptions live in `doc/flowDetails/`.
- Any change to a file under `doc/` updates `doc/DOC_INDEX.csv` in the same change (`heading,description,relative_path`, forward slashes, relative to repo root).
- Feature docs describe the current approved state and are edited in place.

## Progress and memory

- Progress notes: `doc/progress/YYYY-MM-DD_progress.md`, written after a piece of work is complete.
- Decisions: `doc/decisions/decision_log.md`. Add a row for every decision and mark it `Proposed`, `Accepted` or `Superseded`.
- Use IST timestamps in chat-facing progress notes.

## Chat conduct

- Keep the task list current when working on multi-step tasks.
- Be concise. Report what was checked and how it supports the conclusion.
- When a decision belongs to the product owner, put it in `doc/questions/domain_expert_questions.csv` or ask directly. Do not guess.
