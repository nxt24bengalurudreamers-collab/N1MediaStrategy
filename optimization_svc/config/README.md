# config (optimization)

`kpi_definitions.json`: one entry per KPI the analysis supports (CPA, CPCV, CPV, vCPM, video completion rate).

Each entry has:

- `key`: lower-case name matched against the brief's KPI name;
- `aliases`: other names that match (for example `vcr` for video completion rate);
- `name` and `formula`: display text, documentation only (the analysis does not parse it);
- `direction_default`: used only when the brief gives no direction (the brief always gives one);
- `numerator` and `denominator`: source columns; the actual value is the sum of the numerator over the sum of the denominator, times `scale`;
- `scale`: 1, or 1000 for vCPM;
- `source_columns`: the columns the KPI uses, from `cost`, `conversions`, `starts`, `completes`, `viewable`. The numerator and denominator must be listed here;
- `tracking_break_applies`: true only for CPA (a line with clicks but no conversions is a tracking break, G-11).

The file is read from `KPI_DEFINITIONS_FILE` (a relative path is taken from the repo root). When the variable is not set, the default is `optimization_svc/config/kpi_definitions.json`. The file is read once per process; restart the service after an edit. An unknown column or a missing numerator or denominator raises an error at load time.

Thresholds are not in this folder. They come from environment variables: `DEFAULT_WINDOW_DAYS`, `DEFAULT_HORIZON_DAYS`, `MAX_STEP_SIZE_PCT`, `PACING_BAND_LOW_PCT`, `PACING_BAND_HIGH_PCT`, `KPI_GOOD_INDEX`, `TRACKING_BREAK_MIN_CLICKS`.
