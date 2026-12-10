# export (Excel plan)

Writes the final strategy plan to Excel (sheets: Plan, Channels, Flighting, Assumptions, Trace summary). Enabled by `FEATURE_EXPORT_XLSX`.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- Excel writer module and its tests
- Sheet templates in code, not as binary files

## What does not go here

- Binary template files that are edited by hand
- Projected numbers presented as observed (keep the labels)

## Related

- `doc/api/09_api_contract.md` section 3
- `doc/01_product_vision_and_scope.md` section 5
