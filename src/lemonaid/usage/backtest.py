"""How well a typical week would have predicted past 7-day windows, against the clock.

Each past window is scored with a curve built without it. At every hour from 12 hours in to 12
hours before its reset, the share of the window's usage actually spent so far is compared with
the share the clock and the curve expected; the error is the mean absolute difference, in points.
A window with more than one day left out as light is not scored, since no curve is meant to
predict it.
"""

import datetime as dt
import statistics
from collections import abc
from dataclasses import dataclass

from . import weekly

WEEK_S = 7 * 86400
_EDGE_S = 12 * 3600


@dataclass(frozen=True)
class Score:
    start: float  # epoch seconds
    clock: float  # mean absolute error, percentage points
    curve: float


def past_starts(resets_at: float, earliest: float, latest: float) -> list[float]:
    """Starts of the whole windows before the current one, stepping back a week at a time,
    oldest first."""
    starts = []
    start = resets_at - 2 * WEEK_S
    while start >= earliest:
        if start + WEEK_S <= latest:
            starts.append(start)
        start -= WEEK_S

    return starts[::-1]


def score(
    hourly: abc.Mapping[int, float],
    start: float,
    first_day: dt.date,
    today: dt.date,
    tz: dt.tzinfo | None,
    off: abc.Collection[dt.date],
) -> Score | None:
    """None when the window had no usage or holds more than one day in `off`, or the rest of the history
    makes no curve."""
    end = start + WEEK_S
    first = dt.datetime.fromtimestamp(start, tz).date()
    if sum(first + dt.timedelta(days=n) in off for n in range(8)) > 1:
        return None

    curve = weekly.history(hourly, first_day, today, tz, (start, end)).curve
    total = sum(v for h, v in hourly.items() if start <= h < end)
    if not curve or total <= 0:
        return None

    clock, predicted = [], []
    for t in range(int(start + _EDGE_S), int(end - _EDGE_S), 3600):
        actual = sum(v for h, v in hourly.items() if start <= h < t) / total
        clock.append(abs((t - start) / WEEK_S - actual))
        predicted.append(abs(weekly.share(curve.weights, start, t, tz) - actual))

    return Score(start, statistics.mean(clock) * 100, statistics.mean(predicted) * 100)
