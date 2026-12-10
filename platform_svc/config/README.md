# config

Reference data that the service seeds into its tables at first start: roles, default guardrail policies (G-01 to G-20), default approval matrix, the 15-scenario placeholder set.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- Seed files in JSON or YAML, one per table group
- A README-style comment on each key explaining the source (playbook section)

## What does not go here

- Environment values and secrets (those go in `deployement/env/`)
- Client-specific thresholds (store per project in the database)

## Related

- `doc/architecture/06_config_env_vars.md` section 4
- `doc/governance/11_governance_guardrails.md`
