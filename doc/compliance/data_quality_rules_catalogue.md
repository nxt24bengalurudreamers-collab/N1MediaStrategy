# Data quality and schema rules catalogue

Status: Draft (added 2026-12-11)
Checklist items covered: DGV-04, DGV-05, DGV-06, DGV-07, DGV-13
Owner role: Data steward (with Engineering lead)

Compares the quality checks that exist in code today with what the checklist and `doc/data/08_dataset_contract_dv360.md` section 5 expect. Read from code on 2026-12-11; no code was run.

## 1. Checks that exist today

### 1.1 Upload gate (`platform_svc/src/platform_svc/api/routes_platform.py` lines 105-153)

| Rule | Error code (HTTP 422 unless noted) | Evidence |
|---|---|---|
| Use case enabled for the tenant | `NOT_FOUND` (404) | lines 111-114 |
| Path under `_answer_key` rejected | `ANSWER_KEY_FILE_REJECTED` | lines 117-118 |
| File type allowed for the use case | `FILE_TYPE_NOT_ALLOWED` | lines 119-120 |
| File not empty; size ≤ `MAX_UPLOAD_MB` | `VALIDATION_FAILED` | lines 122-125 |
| Readable as a table (for the PII scan) | `FILE_TYPE_NOT_ALLOWED` | lines 130-133 |
| No direct identifiers (e-mail, phone, card, identifier headers) | `PII_BLOCKED` with columns named | lines 134, 149-152; `platform_svc/src/platform_svc/services/pii.py` |
| sha256 of every upload | stored in `uploads.sha256` | line 126 |

### 1.2 Media brief parser (`platform_svc/src/platform_svc/services/brief.py`)

| Rule | Error code | Evidence |
|---|---|---|
| Readable workbook; required sheets present | `BRIEF_INVALID` | lines 59-63, 91-93 |
| Header row and required columns found | `BRIEF_INVALID` | lines 66-78 |
| Required IO Summary labels present (read by label, not cell) | `BRIEF_INVALID` | lines 106-111 |
| Numbers are numbers; dates are dates | `BRIEF_INVALID` with the label | lines 35-56 |
| Currency stated (label or budget header) | `BRIEF_INVALID` "currency is not stated" | lines 117-124 |
| IO budgets sum to total; line budgets sum to IO (tolerance 0.5) | `BUDGET_MISMATCH` with sums | lines 226-234 |
| At least one IO and one line item | `BRIEF_INVALID` | line 236 |

### 1.3 Campaign folder reader (`optimization_svc/src/optimization_svc/ingest/campaign_folder.py`)

| Rule | Result | Evidence |
|---|---|---|
| Exactly one media brief in the folder | `BRIEF_INVALID` | lines 39-40, 130 |
| CSV is UTF-8 and not empty | `DATA_INVALID` | lines 82, 87 |
| Report footer cut; rows whose Date is not `YYYY-MM-DD` dropped (totals) | Count stored as `footer_rows_skipped` in `optimization_input_files` | lines 84-100; `optimization_svc/src/optimization_svc/services/pipeline.py` line 70 |
| Files flagged by the PII scan excluded and listed | `excluded_files`; `uploads.pii_status = files_excluded` | `load_frames` lines 112-123 |
| sha256 per file and manifest | `optimization_input_files.file_sha256`, `uploads.sha256` | `doc/governance/19_optimization_v1_controls.md` section 1 |

### 1.4 Analytics (`optimization_svc/src/optimization_svc/analytics/`)

| Rule | Result | Evidence |
|---|---|---|
| KPI computed only when all needed columns exist; missing ones recorded | `optimization_metric_availability.missing_fields_json`; warning "files do not support KPI" | `kpis.py` lines 60-67; `pacing.py` lines 105-107 |
| Zero denominator → KPI not computable (None), not divided | None value | `kpis.py` lines 70-80 |
| Percent strings converted to ratios (`96.37%` → 0.9637); thousands separators removed | Units explicit in code | `kpis.py` lines 31-37 |
| Brief as-of date differs from last data date | Warning; data date used | `pacing.py` lines 66-68 |
| Ratios computed from summed columns, never averaged | By design | `optimization_svc/config/pivot_kpis_v1.json` `_note` |

### 1.5 Output checks (plans)

Budget within total, IO = sum of lines, no negative line allocation, no new line items, strategy total-budget cell unchanged (`BUDGET_CHANGED`). Evidence: `doc/governance/19_optimization_v1_controls.md` section 5; `strategy_svc/src/strategy_svc/services/plan.py` lines 218-242, 362-365.

## 2. Expected checks vs today

| Expected check | Checklist | Today | Gap |
|---|---|---|---|
| Required columns per DV360 file, with named error | DGV-04 | Brief: yes. CSVs: no required-column check; missing columns only disable KPIs | Add per-file required-column contract with error code |
| Types and units | DGV-04, DGV-06 | Brief numbers and dates checked. CSV values coerced with `errors="coerce"` and **non-numeric cells silently become 0** (`kpis.py` line 56 `fillna(0.0)`) | Count and report coerced cells |
| Date range inside flight | DGV-04 | Not checked (only as-of warning) | Add check |
| Missing values | DGV-05 | Not reported (blank → 0) | Report per column |
| Duplicate rows (line item, date) | DGV-05 | Not checked (contract `08_...` section 5 asks for it) | Add check |
| Negative spend or counts at ingest | DGV-05 | Not checked (only negative output allocations blocked) | Add check |
| Impossible ratios (CTR > 100%, viewable > measurable) | DGV-05 | Not checked | Add check |
| Date gaps in flight | DGV-05 | Not checked | Add check |
| Quality report shown before analysis | DGV-05 | Only warnings and footer counts; no quality report screen | Build report |
| One currency per plan, labelled | DGV-06 | Brief currency required and carried in `budget.currency`; IO header currency read (`brief.py` line 282) but no comparison found; CSV `Advertiser Currency` not compared with the brief | Add currency consistency check |
| Time zone of daily files recorded | DGV-07 | Not recorded. Only `12_DV360_Change_History.csv` states `Date/Time (UTC)`. App timestamps are stored in UTC (`+00:00` in `audit_events.created_at`) | Add time zone to dataset contract and input record |
| Exports logged with user, tenant, plan version, file hash | DGV-13 | `export_downloaded` audit has actor, tenant, run, bytes only (`platform_svc/src/platform_svc/services/plan_runs.py` line 513); plan sha256 is on the approval and `export_created` names the file (line 487) | Add plan version and file sha256 to the download event |
| Bulk export limited to roles | DGV-13 | Any user of the tenant may download an approved run's export (`plan_runs.py` lines 505-510); no bulk export route found | Decide role rule |

Tests that cover today's checks: `optimization_svc/tests/test_campaign_folder.py` (footer, PII, answer-key skip, manifest hash, excluded file), `platform_svc/tests/test_platform.py::test_pii_fixture_is_blocked_and_clean_sample_passes`.

## 3. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | Brief schema checks exist; CSV schema, types and date ranges do not | DGV-04 Partially complete |
| 2 | No missing, duplicate, negative, ratio or date-gap checks; no quality report | DGV-05 Incomplete |
| 3 | Currency carried and labelled; no cross-file consistency check | DGV-06 Partially complete |
| 4 | Time zone not documented for daily files | DGV-07 Incomplete |
| 5 | Download logged without plan version or file hash; no role limit | DGV-13 Partially complete |
