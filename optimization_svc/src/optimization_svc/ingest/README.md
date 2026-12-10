# ingest

`daily_file.py`: parses the DV360 Standard Daily Line Item CSV. Headers are matched by name. The report footer is skipped and counted. A repeated line item and date is rejected (`DATA_INVALID`). Numbers may contain thousands separators, a percent sign or be blank (read as 0).

`reference.py`: finds the reference brief for a use case (path from `platform_svc/config/demo_use_cases.json`) and parses it with `platform_svc.brief`. Raises `NOT_FOUND` when it is missing.
