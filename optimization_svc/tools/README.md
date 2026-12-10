# tools (optimization)

`smoke_optimization.py`: runs the V1 flow against a live stack over HTTP. It signs in (default user `nike.planner`), uploads the DS01 daily file, starts the run, polls to a terminal status, then prints the stages, the diagnosis per line, the actions and the quadrant counts. Exit code 0 when the run succeeds, 1 otherwise.

Defaults: platform at `http://127.0.0.1:8100`, optimization at `http://127.0.0.1:8102`. Options: `--platform-url`, `--optimization-url`, `--user`, `--password-env`, `--file`, `--use-case`, `--timeout`, `--poll`.

The password is read from the environment variable named by `--password-env` (default `SEED_PASSWORD_NIKE_PLANNER`). If that is not set, the line with the same key is read from `platform_svc/.env`, which is git-ignored. The password is never printed.
