# Agent Startup Contract — Media Strategy & Optimization Engine

Any AI agent working in this repository follows the same rules as `CLAUDE.md`. Read `CLAUDE.md` in full before planning, analysing or editing anything. The key points:

1. Read `doc/00_project_instructions_log.md` first. Its instructions are binding.
2. Use `doc/DOC_INDEX.csv` to find the documents for your topic before searching code.
3. Documentation is the approved contract. Do not write product code before the product owner approves the documented design (current phase: Phase 1, design).
4. Use draw.io (`.drawio`) for flows. One flow per file. Include error exits and decision gates.
5. Every AI output carries four layers: observed, analysed, proposed, justified.
6. AI proposes; it never applies a change. Human approval is recorded for every live change.
7. Configuration is in environment variables. Never hard-code models, thresholds, endpoints or secrets.
8. Update `DOC_INDEX.csv` in the same change as any document under `doc/`.
9. Never write the name of any other repository into this repository's files.
