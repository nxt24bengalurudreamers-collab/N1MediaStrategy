# models

`constants.py`: service name, prompt version, stage names, quadrant, pace and KPI state names, the campaign stage list, the check tolerances and the connected-TV line types.

`window.py`: the analysis window (last N dates in the file) and the horizon (the days after the as-of date, capped at the flight end), as small dataclasses with the date rules.

No I/O. Thresholds (pacing band, step size, KPI good index, tracking-break click minimum, default window and horizon) are not here: they come from environment variables.
