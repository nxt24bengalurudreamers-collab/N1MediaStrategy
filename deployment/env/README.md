# env (variable templates)

Example environment files: one per container plus `shared.env.example`. Names and safe example values only.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- `platform_svc.env.example`, `strategy_svc.env.example`, `optimization_svc.env.example`, `frontend_svc.env.example`, `shared.env.example`

## What does not go here

- Real values or secrets (local `.env` files are git-ignored; cloud values come from the secret store)

## Related

- `doc/architecture/06_config_env_vars.md`
