"""Where a 7-day window's usage is headed, hour by hour, by the clock and by a typical week."""

import datetime as dt
import itertools
from collections.abc import Sequence
from dataclasses import dataclass

from . import pace, samples, settings, weekly


@dataclass(frozen=True)
class Point:
    at: float  # epoch seconds
    clock: float  # used percent, if usage follows the clock through the window
    week: float  # used percent, if it follows the typical week
    low: float  # the lowest and highest, if it follows the typical week or any past one
    high: float


@dataclass(frozen=True)
class Projection:
    start: float
    end: float
    now: float
    used_percent: float
    points: tuple[Point, ...]  # hourly from the window's start to its reset


def _cumulative(
    weights: Sequence[float], times: Sequence[float], tz: dt.tzinfo | None
) -> list[float]:
    shares = [0.0]
    for a, b in itertools.pairwise(times):
        shares.append(shares[-1] + weekly.share(weights, a, b, tz))

    return shares


def _scaled(shares: Sequence[float], i_now: int, used: float, factor: float) -> list[float]:
    """Before now the curve's shape through `used`; after it, at `factor` times that level."""
    level = used / shares[i_now]

    return [
        level * share if i <= i_now else used + (share - shares[i_now]) * level * factor
        for i, share in enumerate(shares)
    ]


def projection(s: samples.Sample, now: float, config: settings.UsageConfig) -> Projection | None:
    """None without a typical week, until the window has a pace, or once it has reset."""
    if not s.curve or now >= s.resets_at or not pace.pace(s, now, config):
        return None

    start = pace.window_start(s)
    times = sorted({*(start + h * 3600 for h in range(s.window_minutes // 60)), now, s.resets_at})
    i_now = times.index(now)
    factor = pace.level_factor(s, now)
    week = _cumulative(s.curve.weights, times, s.curve.tz)
    week_path = _scaled(week, i_now, s.used_percent, factor)
    paths = [
        week_path,
        *(
            _scaled(shares, i_now, s.used_percent, factor)
            for shares in (_cumulative(w, times, s.curve.tz) for w in s.curve.weeks)
            if shares[i_now] > 0
        ),
    ]

    return Projection(
        start,
        s.resets_at,
        now,
        s.used_percent,
        tuple(
            Point(
                t,
                s.used_percent * (t - start) / (now - start),
                week_path[i],
                min(p[i] for p in paths),
                max(p[i] for p in paths),
            )
            for i, t in enumerate(times)
        ),
    )
