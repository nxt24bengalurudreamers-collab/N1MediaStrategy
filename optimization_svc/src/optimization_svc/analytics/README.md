# analytics

`pivots.py`: line item, day and channel pivots over the parsed rows, and CSV bytes.

`analysis.py`: the analysis rules, all in code (decision D-008):

- pacing % = cumulative revenue / (line budget x elapsed days / flight days) x 100, bands from settings;
- KPI index from `config/kpi_definitions.json` (actual over the last three days against the brief target);
- quadrant (Q1 to Q4, or not_classified for a tracking break or missing data);
- horizon envelope (prior run rate, clipped to the step size and to the remaining budget);
- viewability guardrail (non-CTV lines in the window).

KPI names, aliases, formulas and direction defaults are in config, not in the code.
