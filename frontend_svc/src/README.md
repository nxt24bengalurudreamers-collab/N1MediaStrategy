# frontend_svc/src

Source code of the web UI (planners, approvers, SMEs, governance officers).

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- `components/`, `pages/`, `api/`, `state/`, `styles/` subfolders
- Entry file that mounts the app

## What does not go here

- Secrets or environment values (the build reads `VITE_*` values from `deployement/env/`)
- Built output (goes to `dist/`, not committed)

## Related

- `doc/architecture/04_system_architecture.md`
- Screen contracts in `frontend_svc/doc/`
