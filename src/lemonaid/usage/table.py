"""One row per limit window, worst pace first, for the inbox's usage view."""

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass

from . import color, pace, samples, settings


@dataclass(frozen=True)
class Week:
    """A window judged against the typical week instead of the clock."""

    pace: float | None
    elapsed_percent: float
    projected_percent: float | None
    projected_range: tuple[float, float] | None


@dataclass(frozen=True)
class Row:
    window: str
    used_percent: float
    pace: float | None  # None while too little of the window has elapsed
    elapsed_percent: float
    resets: str
    week: Week | None


def _week(s: samples.Sample, now: float, config: settings.UsageConfig) -> Week | None:
    if not s.curve:
        return None

    p = pace.pace(s, now, config)

    return Week(
        color.pace_ratio(s, now, config),
        pace.elapsed_percent(s, now),
        p.projected_percent if p else None,
        p.projected_range if p else None,
    )


def _row(key: str, s: samples.Sample, now: float, config: settings.UsageConfig) -> Row:
    clock = dataclasses.replace(s, curve=None)

    return Row(
        key,
        s.used_percent,
        color.pace_ratio(clock, now, config),
        pace.elapsed_percent(clock, now),
        pace.resets(s, now),
        _week(s, now, config),
    )


def rows(
    current: Mapping[str, samples.Sample], now: float, config: settings.UsageConfig
) -> list[Row]:
    """Sorted by the pace alerts use: the typical week's where there is one."""
    built = [_row(key, s, now, config) for key, s in current.items()]

    def acted_on(r: Row) -> float | None:
        return r.week.pace if r.week else r.pace

    return sorted(built, key=lambda r: (acted_on(r) is None, -(acted_on(r) or 0)))


def percent_cell(percent: float) -> str:
    return f"{percent:.0f}%"


def projected_cell(week: Week) -> str:
    """For example `114% (98-132%)`, the range from the past whole weeks."""
    if week.projected_percent is None:
        return "-"

    text = f"{week.projected_percent:.0f}%"
    if not week.projected_range:
        return text

    low, high = week.projected_range
    return f"{text} ({low:.0f}-{high:.0f}%)"
