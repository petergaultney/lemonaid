"""Pace of usage against the straight line to a window's reset, or, for a window with a typical
week, against how that week usually goes."""

import datetime
from dataclasses import dataclass

from . import level, samples, settings, weekly


@dataclass(frozen=True)
class Pace:
    elapsed_percent: float
    projected_percent: float  # at reset, if the rate so far continues
    runout_at: float  # epoch seconds when usage would reach 100%
    projected_range: tuple[float, float] | None  # low and high, going as each past week did


def window_start(s: samples.Sample) -> float:
    return s.resets_at - s.window_minutes * 60


def clock_elapsed_percent(s: samples.Sample, now: float) -> float:
    return (now - window_start(s)) / (s.window_minutes * 60) * 100


def elapsed_percent(s: samples.Sample, now: float) -> float:
    """The share of the window's usage a typical week has spent by now, or else of its time."""
    if not s.curve:
        return clock_elapsed_percent(s, now)

    return weekly.share(s.curve.weights, window_start(s), now, s.curve.tz) * 100


def level_factor(s: samples.Sample, now: float) -> float:
    """What a typical week's projection multiplies the window's level so far by; see `level`."""
    if not s.curve:
        return 1.0

    return level.factor(s.curve, window_start(s), s.curve.through, now)


def _remaining_share(s: samples.Sample, now: float) -> float:
    """Not always 1 minus the share elapsed: a window that crosses a clock change repeats or
    misses an hour of the typical week."""
    if not s.curve:
        return 1 - clock_elapsed_percent(s, now) / 100

    return weekly.share(s.curve.weights, now, s.resets_at, s.curve.tz)


def _projected(used: float, elapsed_share: float, remaining_share: float, factor: float) -> float:
    return used + remaining_share * used / elapsed_share * factor


def _time_at(s: samples.Sample, percent: float) -> float:
    if not s.curve:
        return window_start(s) + percent / 100 * s.window_minutes * 60

    return weekly.time_at_share(s.curve.weights, window_start(s), percent / 100, s.curve.tz)


def _projected_range(
    s: samples.Sample, now: float, factor: float, typical: float
) -> tuple[float, float] | None:
    """`typical` counts too: a past week with no usage by now has no projection of its own, but
    still pulls the typical week's."""
    if not s.curve:
        return None

    projections = [
        _projected(s.used_percent, share, weekly.share(week, now, s.resets_at, s.curve.tz), factor)
        for week in s.curve.weeks
        if (share := weekly.share(week, window_start(s), now, s.curve.tz)) > 0
    ]

    return (min(typical, *projections), max(typical, *projections)) if projections else None


def ready(s: samples.Sample, elapsed: float, config: settings.UsageConfig) -> bool:
    """Whether a window has a pace yet: once enough of it has elapsed, or enough is used."""
    return elapsed > 0 and (
        elapsed >= config.pace_min_elapsed_percent or s.used_percent > config.pace_min_used_percent
    )


def pace(s: samples.Sample, now: float, config: settings.UsageConfig) -> Pace | None:
    """None until the window is `ready`, or while nothing is used, to project from."""
    elapsed = elapsed_percent(s, now)
    if not ready(s, elapsed, config) or s.used_percent <= 0:
        return None

    factor = level_factor(s, now)
    projected = _projected(s.used_percent, elapsed / 100, _remaining_share(s, now), factor)

    return Pace(
        elapsed,
        projected,
        _time_at(s, elapsed + (100 - s.used_percent) * elapsed / (s.used_percent * factor)),
        _projected_range(s, now, factor, projected),
    )


def elapsed_label(s: samples.Sample) -> str:
    return "typical-week elapsed" if s.curve else "elapsed"


def _of_window(s: samples.Sample) -> str:
    return "of a typical week" if s.curve else "of window"


def clock(epoch: float) -> str:
    return datetime.datetime.fromtimestamp(epoch).astimezone().strftime("%a %H:%M %Z")


def _duration(seconds: float) -> str:
    minutes = max(0, int(seconds // 60))
    days, rest = divmod(minutes, 24 * 60)
    hours, minutes = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h"

    return f"{hours}h {minutes}m" if hours else f"{minutes}m"


def resets(s: samples.Sample, now: float) -> str:
    """For example `in 3d 4h (Tue 23:30 EDT)`."""
    return f"in {_duration(s.resets_at - now)} ({clock(s.resets_at)})"


def describe(s: samples.Sample, now: float, config: settings.UsageConfig) -> str:
    """Elapsed share plus projection (or run-out time)."""
    p = pace(s, now, config)
    if not p:
        return f"{elapsed_label(s)} {elapsed_percent(s, now):.0f}%"

    if p.projected_percent > 100:
        return f"{elapsed_label(s)} {p.elapsed_percent:.0f}%, runs out {clock(p.runout_at)}"

    return f"{elapsed_label(s)} {p.elapsed_percent:.0f}%, projected {p.projected_percent:.0f}% at reset"


def over_message(key: str, s: samples.Sample, p: Pace) -> str:
    hours = (s.resets_at - p.runout_at) / 3600

    return (
        f"{key}: on track to run out {clock(p.runout_at)}, {hours:.1f}h before reset "
        f"(used {s.used_percent:g}% at {p.elapsed_percent:.0f}% {_of_window(s)})"
    )


def recovered_message(key: str, s: samples.Sample, p: Pace) -> str:
    return (
        f"{key}: back on pace, projected {p.projected_percent:.0f}% at reset "
        f"(used {s.used_percent:g}% at {p.elapsed_percent:.0f}% {_of_window(s)})"
    )
