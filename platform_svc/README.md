# platform_svc (container, localhost:8100)

The shared platform: sign-in and sessions, environments, use cases, uploads with the PII gate, feedback, the admin
endpoints, the run engine that the strategy and optimization containers use, the brief parser, the LLM adapters, the
plan contracts and the Excel helper. It runs the migrations of all containers at start-up.

- Start: `platform_svc\run_platform.bat` (or `start.bat`). Settings: `platform_svc\.env` (from `.env.example`).
- Code: `src/platform_svc/` (the library and `main.py`), `src/platform_svc/llm/` (Bedrock, Dentsu gateway, GCP Vertex AI, mock).
- Other folders: `config/` (environments, seed users, demo use cases), `migrations/` (control store tables),
  `schemas/` (plan and chat contracts), `fixtures/` (test files), `tools/` (environment check, create user), `tests/`.
- `prompts/` is empty by design: the platform makes no model calls.
