"""How well a typical week would have predicted past 7-day windows, against the clock.

Each past window is scored with a curve built without it. At every hour from 12 hours in to 12
hours before its reset, the share of the window's usage actually spent so far is compared with
the share the clock and the curve expected; the error is the mean absolute difference, in points.
At the same hours, each way of projecting the window's total from its usage so far is compared
with the total it reached, as the mean absolute error in percent of that total. The projection
that uses the week before sees hourly usage only up to the start of each day, as the daily cache
would give it.
A window with more than one day left out as light is not scored, since no curve is meant to
predict it.
"""

import datetime as dt
import statistics
from collections import abc
from dataclasses import dataclass

from . import level, weekly

_EDGE_S = 12 * 3600


@dataclass(frozen=True)
class Projected:
    """Mean absolute error of the projected total, in percent of the actual total."""

    clock: float
    curve: float
    level: float  # the curve, with the window's level blended with the week before


@dataclass(frozen=True)
class Score:
    start: float  # epoch seconds
    clock: float  # mean absolute error of the share spent, percentage points
    curve: float
    projected: Projected


def past_starts(resets_at: float, earliest: float, latest: float) -> list[float]:
    """Starts of the whole windows before the current one, stepping back a week at a time,
    oldest first."""
    starts = []
    start = resets_at - 2 * level.WEEK_S
    while start >= earliest:
        if start + level.WEEK_S <= latest:
            starts.append(start)
        start -= level.WEEK_S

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
    end = start + level.WEEK_S
    first = dt.datetime.fromtimestamp(start, tz).date()
    if sum(first + dt.timedelta(days=n) in off for n in range(8)) > 1:
        return None

    curve = weekly.history(hourly, first_day, today, tz, (start, end)).curve
    total = sum(v for h, v in hourly.items() if start <= h < end)
    if not curve or total <= 0:
        return None

    clock, predicted, projected = [], [], []
    for t in range(int(start + _EDGE_S), int(end - _EDGE_S), 3600):
        so_far = sum(v for h, v in hourly.items() if start <= h < t)
        elapsed = (t - start) / level.WEEK_S
        share = weekly.share(curve.weights, start, t, tz)
        clock.append(abs(elapsed - so_far / total))
        predicted.append(abs(share - so_far / total))
        if so_far > 0 and share > 0:
            day = dt.datetime.combine(dt.datetime.fromtimestamp(t, tz).date(), dt.time(), tz)
            f = level.factor(curve, start, day.timestamp(), t)
            projected.append(
                [
                    abs(p / total - 1)
                    for p in (
                        so_far / elapsed,
                        so_far / share,
                        so_far + (1 - share) * so_far / share * f,
                    )
                ]
            )

    if not projected:
        return None

    return Score(
        start,
        statistics.mean(clock) * 100,
        statistics.mean(predicted) * 100,
        Projected(*(statistics.mean(errors) * 100 for errors in zip(*projected, strict=True))),
    )
