# tools (strategy)

Command-line helpers for the strategy service. Nothing here is imported by the running service.

## What is here

- `smoke_strategy.py`: runs the strategy flow against a live stack. It signs in on the platform (port 8100), uploads the DS01 brief, starts a run on strategy (port 8101), polls until the run finishes, and prints the stages and the channel split. The exit code is 0 only when the run succeeded.

Usage, from the repository root, with the services started (start.bat):

    .venv\Scripts\python.exe strategy_svc\tools\smoke_strategy.py

Options: `--user`, `--password-env`, `--brief`, `--use-case`, `--platform-base`, `--strategy-base`, `--timeout`.

The password comes from the environment variable named by `--password-env` (default `SEED_PASSWORD_NIKE_PLANNER`). If that is not set, it is read from `platform_svc/.env`, which is git-ignored. The password is never printed.

## What does not go here

- Code used by the running service.
- Secrets or client files. The default brief is the synthetic CH031 pack.
