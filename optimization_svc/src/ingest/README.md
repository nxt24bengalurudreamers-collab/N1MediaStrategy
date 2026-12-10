# ingest

Reads the DV360 pack files and the IO workbook (Excel and CSV), checks keys, duplicates and missing days, reconciles budgets, and writes `dataset_version` validation results.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- One reader per file role (see the role table in the dataset contract)
- Reconciliation checks

## What does not go here

- Reading `_answer_key/` (rejected at upload, and never read by the product)
- Model calls

## Related

- `doc/data/08_dataset_contract_dv360.md` sections 2 to 5
