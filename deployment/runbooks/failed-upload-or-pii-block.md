# Failed upload or PII block

Status: Draft (added 2026-12-11). Covers checklist OBS-10.

Use when a user cannot upload a brief or a daily file, or the campaign folder shows excluded files.

Route: `POST /api/platform/v1/uploads` (`platform_svc/src/platform_svc/api/routes_platform.py:106-155`). Every attempt that passes the type and size checks writes an `uploads` row and an `audit_events` row (`upload_stored` or `pii_blocked`).

## 1. Read the error code the UI shows

| Code | Cause | What the user does |
|---|---|---|
| `NOT_FOUND` "use case is not enabled for this environment" | Wrong environment or use case | Check the environment in the top bar; admin checks `platform_svc/config/demo_use_cases.json` |
| `ANSWER_KEY_FILE_REJECTED` | Path contains `_answer_key` | Use the real input file, not a test oracle |
| `FILE_TYPE_NOT_ALLOWED` "this use case accepts ..." | Extension not allowed | Save as the listed type (`.xlsx` for briefs, `.csv` for daily files) |
| `FILE_TYPE_NOT_ALLOWED` "could not be read as a table" | File is damaged, or is `.xlsm` (the PII scan reads only `.xlsx` as a workbook) | Re-save as `.xlsx` without macros |
| `VALIDATION_FAILED` "the file is empty" | Zero bytes | Re-export the file |
| `VALIDATION_FAILED` "larger than N MB" | Above `MAX_UPLOAD_MB` (default 25) | Split by date range or remove unused sheets |
| `PII_BLOCKED` | Direct identifiers found; file not stored. Details list `columns` and finding kinds and counts | See section 2 |

## 2. PII block

1. Look at the `columns` in the error (also Admin → Governance → uploads, `pii_findings`). Values are never shown.
2. The user removes or aggregates those columns (for example drop `Email`, `Phone`, names; keep ids and metrics) and uploads again.
3. Do **not** turn off `PII_SCAN_ON_UPLOAD` to get a file through. That needs the product owner and DPO approval and a decision row.
4. If the finding is a false positive (for example a card-like number in a column without "id" in the header), rename the column to include `id` only if it really is an internal id; otherwise raise it with the engineering lead.

## 3. Campaign folders (optimization)

- Selecting a folder (`POST /api/optimization/v1/campaign-folders/{folder_id}/select`) scans every CSV. Files with findings are listed in `excluded_files` and left out of the run; the input is marked `files_excluded` (`optimization_svc/src/optimization_svc/api/routes.py:97-125`).
- Fix: clean the CSV in the folder under `CAMPAIGN_FOLDERS_ROOT`, then select the folder again.

## 4. Failed export

- `APPROVAL_REQUIRED` on `GET .../runs/{run_id}/export`: approve the plan first.
- `NOT_FOUND` "stored object not found": the export file is missing from storage; see `restore-from-backup.md` (object versions).

## 5. Record

Repeated PII blocks from one client: tell the client account lead so the source export is fixed. Record notable cases in `doc/incidentAnalysis/YYYY-MM-DD_<slug>.md` (IST times).
