# fixtures (strategy)

Expected results for the two demo briefs, used by the tests in `strategy_svc/tests/`. The briefs themselves are read from the CH031 demo pack (`doc/data/CH031_DV360_Synthetic_Datasets/`); nothing here is client data.

## What is here

- `ds01_strategy_expected.json`: Northwind Snacks, US, awareness, USD 235,300. Channel amounts (social 70,590, programmatic 129,415, search 35,295; shares 30, 55, 15; lead programmatic), the resized DV360 lines and insertion orders, the two proposed lines (social CPM 8.0, search CPA 60.0), and the change-request example (shift 5 points from social to search, total unchanged).
- `ds02_strategy_expected.json`: Lumora Skincare, UK, conversion, GBP 65,800. Channel amounts (social 16,450, programmatic 23,030, search 26,320; shares 25, 35, 40; lead search).
- `guardrail_statuses_expected.json`: every guardrail from the brief stays `not_evaluated` in a strategy run, with no observed value.

These values were checked against the V1 output before the layout change. If the mock changes them, the tests fail. Update a fixture only with a reason and a decision-log entry, never just to match new output.

## What does not go here

- Client files and answer-key files.
- Hand-typed briefs. Use the demo pack.
