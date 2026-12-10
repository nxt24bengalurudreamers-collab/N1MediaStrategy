# tests (strategy)

pytest tests for the strategy service. Run from the repository root:

    .venv\Scripts\python.exe -m pytest strategy_svc/tests -q -W ignore

## What is here

- `conftest.py`: puts the three service packages on the path, then sets up one temporary database, the object store and the mock LLM (`platform_svc.testing.configure` and `prepare`).
- `api_helpers.py`: demo pack paths, fixture loading, sign-in, upload, start a run and wait for it.
- `test_checks.py`: budget, grounding, flight-date and share rules, on small hand-made plans.
- `test_mock_responder.py`: DS01 and DS02 numbers against `fixtures/`, schema validity, code checks, guardrail statuses, determinism, the change request.
- `test_brief_facts.py`: the migration creates `strategy_brief_facts`, a run stores one row, the brief-facts route and its environment rule.
- `test_api.py`: the full DS01 run, a question and a change request (version 2, total unchanged), the export gate, DS02, the error envelope.

The tests that need the CH031 demo pack skip with a reason when the pack is not present.

## What does not go here

- The answer key (`_answer_key` in the demo pack). It is a test oracle for the optimization side and is never read here.
- Live LLM calls. The tests use the mock provider.
