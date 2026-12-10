# state

Client state: current user and roles, form drafts (kept in memory; browser storage only for per-viewer conveniences), feature flags from the build.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- Stores and selectors

## What does not go here

- Server data copies that can go stale (re-fetch instead)
- Any storage of personal data beyond the session

## Related

- `doc/architecture/06_config_env_vars.md` section 7
