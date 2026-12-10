# tools

Repo-wide developer and maintenance tools that do not belong to one container. Service-specific scripts stay in that service's `tools/`.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- Repo checks: link checker for `doc/`, `DOC_INDEX.csv` consistency check, draw.io XML validator
- Small utilities used by more than one container (for example dataset pack inspection)
- Each script has a one-line header comment stating its purpose and how to run it

## What does not go here

- Anything the running product imports (only services import their own code)
- Real client data or secrets

## Related

- `doc/DOCUMENTATION_LAYOUT.md`
- `doc/DOC_INDEX.csv`
