# CH031 · Synthetic DV360 datasets (30 campaigns, flight start to as-of date)

Synthetic, DV360-style exports for building and testing an automation that reads a live campaign, checks pacing and KPIs against the signed IO, places every line item in the four-quadrant model and recommends optimisations. Every advertiser, ID and number is fictional.

## Data coverage
Every dataset holds daily data from the **first day of the flight** to its **as-of date**, the day the analysis takes place. Days after the as-of date have not happened yet.
- **Launch stage** (6 datasets): the first 10 days of the flight.
- **Mid-flight** (15 datasets): the first 20 days.
- **Landing** (9 datasets): the whole flight, 30 or 31 days.

Injected issues start on a specific flight day (see `_answer_key/scenario_key.csv`); the days before it are normal delivery, so a baseline can be built for every line item.

## Contents
- `datasets_manifest.csv`: one row per dataset (advertiser, market, currency, objective, flight start and end, data start, as-of date, stage at the as-of date, days of data).
- `DSxx_<Advertiser>_<Market>_<Objective>/`: one folder per campaign, 30 in total.
- `data_dictionary.csv`: every column in every file, including each sheet of the IO workbook.
- `_answer_key/`: ground truth for testing. `scenario_key.csv` says what was injected, on which flight day and date, where it shows and the expected quadrant and action; `daily_line_item_truth.csv` gives pacing, KPI index, quadrant, guardrail and data-quality flags per line item per day from flight start; `gen_dv360.py` regenerates everything. Hold this folder back for blind testing.

## Files in each dataset folder
| File | What it is | Grain |
|---|---|---|
| 00_Media_Brief_IO.xlsx | Signed IO and media brief as an Excel workbook. Sheets: IO Summary (campaign, flight, total budget, data coverage, pacing and performance rules), Insertion Orders, Line Items (budget, KPI, KPI target, frequency cap), Guardrails | Campaign |
| 00_SDF-InsertionOrders.csv, 00_SDF-LineItems.csv | Settings snapshot in SDF-like columns: budget, pacing, frequency, bidding, targeting, deals | IO / line item |
| 01_DV360_Standard_Daily_LineItem.csv | Delivery, cost breakdown, clicks, conversions, Active View, video | Day x line item |
| 02_DV360_Creative.csv | Creative performance | Day x line item x creative |
| 03_DV360_Exchange_InventorySource.csv | Supply: exchange and inventory source (open auction, PMP, PG) | Day x line item x exchange |
| 04_DV360_Device_Environment.csv | Device type x environment | Day x line item x device |
| 05_DV360_Geography.csv | Region | Day x line item x region |
| 06_DV360_Age_Gender.csv | Demographics | Day x line item x age x gender |
| 07_DV360_TimeOfDay_InsertionOrder.csv | Hour of day | Day x IO x hour |
| 08_DV360_Video.csv | Video funnel: starts, quartiles, completes, TrueView views, skips | Day x video line item |
| 09_DV360_UniqueReach_Cumulative.csv | Cumulative unique reach and frequency since the flight start | Day x line item |
| 10_DV360_Floodlight_Activity.csv | Conversions by Floodlight activity (main + secondary) | Day x line item x activity |
| 11_3P_Verification_BrandSafety_IVT.csv | Third-party verification: brand safety, IVT, in-view | Day x line item |
| 12_DV360_Change_History.csv | Settings changes from launch (IO activation) to the as-of date | Change |

## Export format: read this before parsing
Files 01-10 end like an offline report download: data rows, a totals row with blank dimensions, a blank line, then metadata (Report Time, Date Range, Group By, MRC note, advertiser filter). Rates are strings with a % sign ("0.11%"). Money is in the advertiser currency. A blank cell means not applicable (for example video metrics on display lines). The IO workbook has clean tables with one header row and no total rows.

```python
import io, pandas as pd
def read_dv360(path):
    text = open(path, encoding="utf-8").read().split("\n\n")[0]   # stop at the footer
    df = pd.read_csv(io.StringIO(text))
    return df[df["Date"].notna()]                                    # drop the totals row

io_sheets = pd.read_excel("00_Media_Brief_IO.xlsx", sheet_name=None)  # dict of DataFrames, one per sheet
```

## Rules used for the ground truth (implement the same ones)
- Pacing % = cumulative Revenue (Adv Currency) from the flight start / (line item budget x flight days elapsed / flight days). On track 90-110%; under < 90%; over > 110%. A line that runs out of budget before the flight ends is "Over (budget exhausted early)".
- KPI index, trailing 3 days = target / actual for lower-is-better KPIs (CPA, CPC, vCPM, CPCV, CPV) and actual / target for higher-is-better (video completion rate). Good if >= 0.95.
- Quadrants: Q1 good pacing / good performance; Q2 good pacing / low performance; Q3 low pacing / good performance; Q4 low pacing / low performance. Over-pacing is off-pace, not good pacing.
- KPIs: CPA = Revenue / Total Conversions; CPC = Revenue / Clicks; vCPM = Revenue / Viewable Impressions x 1000; CPCV and CPV = Revenue / Complete Views; completion rate = Complete Views / Starts.
- Guardrails: viewability >= 70% (Display, Video, YouTube), IVT <= 2%, brand-unsafe <= 0.5%.

## Notes
- 12 scenario types across 30 datasets, including healthy controls; details sit in `_answer_key/scenario_key.csv`.
- Breakdown files reconcile exactly to file 01 for impressions, clicks, conversions and revenue; in file 10, the main activity reconciles to file 01's Total Conversions.
- Column names follow DV360 report-builder and SDF conventions, but layouts are simplified; they are not an exact copy of any DV360 export. FX rates and cost levels are illustrative.
