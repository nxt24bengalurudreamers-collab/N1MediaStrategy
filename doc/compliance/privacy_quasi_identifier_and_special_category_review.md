# Quasi-identifier, small-cell and special-category review

Status: Draft (added 2026-12-11)
Checklist items covered: PRV-07, PRV-08, PRV-09
Owner role: Privacy / DPO (with Data steward)

Regulatory references (GDPR Recital 26, Art. 9; ICO anonymisation guidance) are pointers, not legal advice.

## 1. Method (read-only, 2026-12-11)

- Read every CSV under `localOnly/general/inputs/CH031_DV360_Synthetic_Datasets` (436 files, 32 campaign folders, `_answer_key` skipped) with a throwaway script outside the repository. Collected distinct values of dimension and targeting columns and the minimum impressions per row. E-mail values were counted, never printed.
- Reused DB facts from `doc/compliance/2026-12-11_evidence_db_and_code_checks.md` (KPI rows, row counts).
- Read the brief workbook labels (`00_Media_Brief_IO.xlsx`, IO Summary): no person fields (no contact, author or planner name).

## 2. Nature of the data

DV360 delivery reports are **aggregates of ad impressions**, not records of people. A row such as "2026-11-20, line item X, age 25-34, Female, 1,200 impressions" counts ad events across many users. No user, cookie, device or IP identifier exists in any file.

## 3. Quasi-identifiers per dataset

| File | Quasi-identifier columns | Values seen (synthetic) | Smallest row (impressions) | Single-out risk |
|---|---|---|---|---|
| `06_DV360_Age_Gender.csv` | Date, Age, Gender | Age bands 18-24 … 65+, Unknown; Female, Male, Unknown | 45 | Low: bands, not ages; counts of impressions, not people. Two dimensions are never joined with geo or device in one file |
| `05_DV360_Geography.csv` | Date, Country, Region | 10 country codes; about 50 regions at state or province level (for example California, London, Delhi) plus Other | 851 | Low: region level only; no postcode, city or lat/long |
| `04_DV360_Device_Environment.csv` | Date, Device Type, Environment | Connected TV, Desktop, Smart Phone, Tablet; App, Web | 182 | Low |
| `07_DV360_TimeOfDay_InsertionOrder.csv` | Date, Time of Day | Hour 0-23 | 98 | Low: hour by IO, no geo or demo in the same file |
| `02_`, `03_`, `08_`-`11_` | Creative, exchange, inventory source | Business entities | Not measured | None (not about people) |
| Stored KPI rows (`optimization_kpi_rows`) | Dimension key and value (age, gender, country, region, device_type, time_of_day, exchange, creative, line_item, insertion_order, inventory_source, environment, all) | One dimension per row | Minimum source `row_count` ≥ 10 (evidence note) | Low |

**Why the combination does not single out a person:** each file carries at most two person-related dimensions plus a date, values are coarse bands or regions, and the measures are impression and cost totals. Files cannot be joined to rebuild a person because they share only Date and Line Item, not a user key.

**Residual risk:** with real data, a small region × day × line item cell (for example a niche B2B line in a small region) could have very few impressions. No code suppresses small cells today.

## 4. Columns with direct or contextual risk

| Column | File | Content | Risk | Current control |
|---|---|---|---|---|
| **Changed By** | `12_DV360_Change_History.csv` | Staff e-mails (152 values, all on the reserved domain `agency.example`) | Direct identifier (personal data of staff) | Whole file excluded at folder selection (`uploads.pii_status = files_excluded`); never read |
| Date/Time (UTC) with Changed By | same | Who changed what and when | Personal data together with the e-mail | Same (excluded) |
| Old Value / New Value | same | Setting values, may include click-through URLs | Low; URLs could carry tracking parameters | Same (excluded) |
| **Name** | `00_SDF-*.csv` | IO and line item names (for example `NWS_US_UF_CTV_Premium_PG`) | None: entity names, not people | Not needed |
| **Timestamp** | `00_SDF-*.csv` | Entity last-modified time | None alone (no user column) | Not needed |
| **Audience Targeting - Include** | `00_SDF-LineItems.csv` | `1P: CRM_Lapsed_2024`, `1P: SiteVisitors_30d`, `In-market / affinity (category)` | Labels only; first-party CRM lists are built from client customer data upstream, but no member data reaches the tool | Sent to the model as a setting (`SDF_LI_FIELDS`) |
| **Geography Targeting - Include** | `00_SDF-LineItems.csv` | Country (all regions) or region lists (for example `Maharashtra; Karnataka`) | None | Sent as a setting |
| Floodlight Activity Name | `10_` | Purchase, Lead Form Submit, Quote Start, App Install, Registration Complete and similar | None (event names) | Aggregated |

## 5. Special-category scan (PRV-09)

| Check | Result |
|---|---|
| Audience labels (3 distinct) for health, religion, ethnicity, sexual orientation, political, biometric, children terms | None found |
| Floodlight activity names (10 distinct) | None found |
| Age bands below 18 | None (lowest band 18-24) |
| Code that flags or drops sensitive segment labels | **None exists** |

Note for LEG-14 (not in this scope): the pack includes home loans, banking, insurance and real-estate advertisers (for example DS04, DS12, DS16, DS29). Housing and credit are special ad categories on major platforms; targeting proposals for them need a rule.

## 6. Small-cell threshold proposal (PRV-08)

`doc/architecture/06_config_env_vars.md` line 104 already documents `PII_MIN_GROUP_SIZE` (default 10) but **no code reads it** (grep of `platform_svc`, `strategy_svc`, `optimization_svc`). The only related code is `dimension_highlights(min_share=0.03)` in `optimization_svc/src/optimization_svc/analytics/pivots.py` line 127, which ranks by spend share and is not a privacy control.

Proposal (for approval before any code change):

| Env var | Proposed default | Rule |
|---|---|---|
| `PII_MIN_GROUP_SIZE` (documented) | 10 | Minimum source rows per aggregated cell |
| `PII_MIN_CELL_IMPRESSIONS` (new, proposed) | 100 (to confirm with DPO) | A demographic, geo, device or time-of-day cell below this is merged into "Other" before display, export or LLM use |
| `PII_SENSITIVE_SEGMENT_TERMS_FILE` (new, proposed) | config file of terms | Audience labels matching a term are flagged and dropped before storage and prompts |

## 7. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | Review done on synthetic data only; DPO has not reviewed | PRV-07 Partially complete |
| 2 | No small-cell suppression in code; `PII_MIN_GROUP_SIZE` documented but unused | PRV-08 Incomplete |
| 3 | No sensitive-segment flag or drop; scan was manual and one-off | PRV-09 Partially complete |
| 4 | PII scanner does not detect IP, device, cookie or user IDs | Linked to PRV-04 (outside scope) |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Privacy / DPO | | | |
| Data steward | | | |
