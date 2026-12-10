"""Analysis window and horizon: small dataclasses and the date rules that define them. No I/O.

The analysis window is the last `window_days` distinct dates in the daily file (fewer when the file is shorter).
The horizon is the `horizon_days` days after the as-of date (the last date in the file), capped at the flight end.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class AnalysisWindow:
    dates: tuple[dt.date, ...]

    @property
    def start(self) -> dt.date:
        return self.dates[0]

    @property
    def end(self) -> dt.date:
        return self.dates[-1]

    @property
    def days(self) -> int:
        return len(self.dates)

    def last(self, count: int) -> tuple[dt.date, ...]:
        """The last `count` dates of the window (used for the KPI index, which reads the last three days)."""
        return self.dates[-count:]


@dataclass(frozen=True)
class Horizon:
    start: dt.date
    end: dt.date
    days: int  # effective days, after the cap at the flight end


def select_window(dates: list[dt.date], window_days: int) -> AnalysisWindow:
    """The last `window_days` dates of a sorted list of distinct dates."""
    return AnalysisWindow(tuple(dates[-window_days:]))


def plan_horizon(as_of: dt.date, horizon_days: int, flight_end: dt.date) -> Horizon:
    start = as_of + dt.timedelta(days=1)
    end = min(start + dt.timedelta(days=horizon_days - 1), flight_end)
    return Horizon(start=start, end=end, days=max(1, (end - start).days + 1))
