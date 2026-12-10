# config (strategy)

Reference tables for the strategy engine: channel catalogue, market availability rules (for example TikTok not in India), default rate assumptions and seasonality.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- JSON or YAML files, each key with its source (playbook section or client input)

## What does not go here

- Client-specific rates (store per project, from the brief)
- Secrets

## Related

- `doc/architecture/06_config_env_vars.md` section 4
- `doc/governance/11_governance_guardrails.md` (G-18)
