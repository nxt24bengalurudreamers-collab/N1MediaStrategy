# 08 — Dataset Contract (CH031 DV360 pack and IO workbook)

> Update 2026-12-10 (I-53): optimization no longer reads one daily file. It reads the whole campaign folder (brief plus every CSV), see `optimization_campaign_folder_v1.md`. The file layouts below still hold, and each CSV is read the same way.


Status: **Proposal for Gate A.** Source: `platform_svc/doc/CH031_DV360_Synthetic_Datasets.zip` (30 datasets, plus an answer key). Column headers below are logical names; exact headers are confirmed on the first ingest test and then frozen here.

## 1. What the pack contains

- **30 datasets**, `DS01` to `DS30`, one folder each, named `DSnn_<Advertiser>_<Market>_<Objective>`.
- Markets: US, UK, JP, IN, AU, DE, FR, SG, CA, BR. Objectives: awareness, consideration, conversion, leadgen, appinstalls, videoviews.
- Each dataset has the same file set (below), with the currency from its IO workbook (for example INR for DS24).
- **`_answer_key/`** holds `daily_line_item_truth.csv`, `scenario_key.csv` and the generator script. **These are test oracles only.** The product runtime must never read them. Enforced by a rule: the upload service rejects any file in an `_answer_key` path, and the test harness is the only code that loads them.

## 2. File roles (one `dataset_files.file_role` per file)

| File in each dataset folder | file_role | Grain | Used by | Required |
|---|---|---|---|---|
| `00_Media_Brief_IO.xlsx` | `io_workbook` | Four sheets (below) | UC-1 and UC-2 | Yes |
| `00_SDF-InsertionOrders.csv` | `sdf_insertion_orders` | One row per IO | UC-2 cross-check | Optional |
| `00_SDF-LineItems.csv` | `sdf_line_items` | One row per line item | UC-2 cross-check | Optional |
| `01_DV360_Standard_Daily_LineItem.csv` | `dv360_standard_daily` | Line item × day | UC-2 core (spend, impressions, clicks, conversions, reach, viewable) | Yes |
| `02_DV360_Creative.csv` | `dv360_creative` | Creative × day | V2 (creative fatigue) | Optional |
| `03_DV360_Exchange_InventorySource.csv` | `dv360_exchange` | Exchange × day | V2 (driver diagnosis) | Optional |
| `04_DV360_Device_Environment.csv` | `dv360_device_env` | Device × day | V2 | Optional |
| `05_DV360_Geography.csv` | `dv360_geo` | Geo × day | V2 | Optional |
| `06_DV360_Age_Gender.csv` | `dv360_age_gender` | Demo × day | V2; **PII-sensitive dimension** (aggregate only) | Optional |
| `07_DV360_TimeOfDay_InsertionOrder.csv` | `dv360_time_of_day` | Hour × IO | V2 | Optional |
| `08_DV360_Video.csv` | `dv360_video` | Line item × day (video metrics) | UC-2 (VCR, CPCV) | Optional for display-only |
| `09_DV360_UniqueReach_Cumulative.csv` | `dv360_unique_reach` | Cumulative reach by day | UC-2 (reach, frequency) | Optional |
| `10_DV360_Floodlight_Activity.csv` | `dv360_floodlight` | Activity × day | UC-2 (conversions; tracking checks) | Yes for conversion objective |
| `11_3P_Verification_BrandSafety_IVT.csv` | `verification_ivt` | Line item × day | UC-2 (viewability, IVT, brand-unsafe guardrails) | Yes |
| `12_DV360_Change_History.csv` | `dv360_change_history` | Change event | UC-2 (explain changes; learning-phase context) | Yes |

Rule: files with a `Yes` in the Required column must be present to create a `dataset_version` for UC-2. Missing optional files reduce the diagnosis depth and are listed in `validation_summary`.

## 3. IO workbook (`00_Media_Brief_IO.xlsx`) sheets

| Sheet | Content (logical fields) | Maps to |
|---|---|---|
| `IO Summary` (key-value) | Document, Dataset ID, Advertiser, Advertiser ID, Vertical, Market, Currency, Campaign, Campaign ID, Objective, Flight start, Flight end, Flight days, (further rows: budget basis, KPIs, guardrail notes) | `campaigns`, `strategy_requests` |
| `Insertion Orders` | IO ID, Insertion Order name, Budget, Pacing mode | `insertion_orders` |
| `Line Items` | Line Item ID, Line Item name, IO ID, Type (channel type), Budget, KPI, KPI target, KPI direction, Frequency cap per week | `line_items` |
| `Guardrails` | Guardrail, Threshold, Applies to | `guardrail_policies` (overrides defaults per dataset) |

Parsing rules:

1. Read key-value pairs from `IO Summary` by label, not by cell address.
2. Dates are real Excel dates. Budgets are numbers. Currency is read, not assumed.
3. Line budgets must sum to their IO budget; IO budgets must sum to the campaign budget (rule G-01). A mismatch is a validation failure with the detail shown.
4. `KPI direction` decides the KPI index formula (playbook: lower-is-better = target ÷ actual; higher-is-better = actual ÷ target).
5. `Guardrails` thresholds override the env defaults for that dataset only, and the override is logged in `audit_events`.

## 4. Example from the DS24 pack (for the test harness)

| Item | Value |
|---|---|
| Advertiser | Ganga Fresh (FMCG) |
| Market / currency | IN / INR |
| Objective | Awareness |
| Flight | 4 Nov 2026 to 3 Dec 2026 (30 days) |
| IOs | Upper-funnel reach (INR 2,740,000, even pacing); Reach extension (INR 2,480,000, even pacing) |
| Line items | CTV premium (video completion rate, higher is better, cap 3/week); open web OLV 15s (CPCV, lower is better, cap 5/week); YouTube in-stream skippable (CPV, lower is better, cap 5/week); display in-market prospecting (vCPM, lower is better, cap 5/week). Targets are in the workbook |
| Guardrails | Viewability ≥ 70% (not CTV); IVT ≤ 2%; brand-unsafe ≤ 0.5% |

Note: "Insertion Orders" lists budgets that together are INR 5,220,000; the Line Items sheet has four line items summing to INR 5,220,000 as well. The test harness checks that this reconciles.

## 5. Ingest and validation pipeline (V1)

```
upload (zip or files) → unpack to object store → check file roles and names
  → reject any _answer_key path
  → parse IO workbook → check reconciliation
  → load daily facts (file 01) → check keys (line item id exists in IO), no duplicate (line item, date), no missing days in flight
  → cross-check spend totals with SDF and workbook budgets (warning, not failure, in V1)
  → verification file (11): join by line item and date; check viewability, IVT, unsafe rates
  → floodlight (10): check for tracking breaks (zero conversions while clicks hold)
  → change history (12): attach change events to dates
  → PII scan of headers and values (flag age and gender dimensions as aggregate-only)
  → write dataset_version (validated / rejected) with validation_summary
```

## 6. Answer-key checks (Phase 2 test harness only)

| Check | Source | Pass rule (proposed) |
|---|---|---|
| Daily line item spend, impressions, clicks, conversions match truth | `daily_line_item_truth.csv` | Exact for counts; spend within 0.01 |
| Pacing % per line item per day | Truth file (if provided) or recomputed | Within 0.1 percentage points |
| KPI index per line item per day | Truth file | Within 0.01 |
| Quadrant per line item per day | `scenario_key.csv` | ≥ 90% of line-days match (proposed, to confirm with SME) |
| Scenario outcome for the 15-scenario set | `scenario_key.csv` | Recorded per scenario; not a pass or fail |

The harness writes results to `platform.test_runs` **[V1 table, add in Phase 2 DDL]**, a light table keyed by run and scenario.

## 7. Privacy and data handling for the pack

- The pack is labelled synthetic. Real client files follow the same contract but need the approval steps in `governance/12_compliance_privacy_security.md` first.
- Age and gender dimensions (file 06) are shown only at aggregate levels with at least `PII_MIN_GROUP_SIZE` rows per group.
- Advertiser and campaign names are business data, not personal data. Any personal identifier found by the PII scan blocks the upload until masked.

