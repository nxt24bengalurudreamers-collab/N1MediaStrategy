# prompts

Versioned prompt files, loaded by `prompt_id` and version from `PROMPTS_DIR`. Changing a prompt does not need a code change.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- `<prompt_id>/<version>.md` files (for example `explain_layers/v1.md`)
- A short header per file: purpose, expected JSON schema, owner, date

## What does not go here

- Real client data, personal data or example outputs that contain identifiers
- Secrets

## Related

- `doc/architecture/05_ai_agent_and_llm_layer.md` section 3
