# analytics (code only, no LLM)

Pacing %, KPI index (direction from the IO), weighted single KPI, quadrant Q1 to Q4, tracking-break check, volume floors, learning-phase and freeze rules.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- One module per calculation, each with unit tests on small hand-made cases
- Thresholds read from environment variables

## What does not go here

- LLM calls (the narrative comes from `services/`)
- Hard-coded thresholds

## Related

- `doc/governance/11_governance_guardrails.md`
- `doc/03_glossary.md` section 3
