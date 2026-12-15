"""A typical week of usage by hour of the week, from hourly usage totals.

The curve is 168 weights, Monday 00:00 first, summing to 1. Each calendar week is scaled by its
own mean weekday (days off aside) before averaging, so steady growth in usage doesn't let the latest week
dominate the shape.

Days off are left out: a whole week whose total is under a third of the median of the four most
recent weeks, and any Monday to Friday day under a quarter of its own week's median weekday.
Weekend days are never dropped on their own, since a quiet weekend is the pattern being learned.
Comparing weeks with recent ones also leaves out the light weeks before a harness came into
regular use.
"""

import datetime as dt
import statistics
from collections import abc, defaultdict
from dataclasses import dataclass, field

HOURS = 168
_DAY = dt.timedelta(days=1)
_OFF_WEEK_FRACTION = 1 / 3
_OFF_DAY_FRACTION = 1 / 4
_MIN_KEPT_DAYS = 14
_RECENT_WEEKS = 4


@dataclass(frozen=True)
class Curve:
    weights: tuple[float, ...]  # HOURS of them, summing to 1
    weeks: tuple[tuple[float, ...], ...]  # each past week's shape; `weights` averages them
    tz: dt.tzinfo | None  # None is the system's local time
    hourly: abc.Mapping[int, float] = field(default_factory=dict)  # what it was built from
    through: float = 0  # `hourly` holds all usage before this time, epoch seconds


@dataclass(frozen=True)
class History:
    """What the curve was built from, for `lemonaid usage curve`."""

    curve: Curve | None  # None until there is enough history
    days: dict[dt.date, float]
    off: frozenset[dt.date]


def _local(epoch: float, tz: dt.tzinfo | None) -> dt.datetime:
    return dt.datetime.fromtimestamp(epoch, tz)


def _hour_of_week(t: dt.datetime) -> int:
    return t.weekday() * 24 + t.hour


def _monday(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def _off_days(days: abc.Mapping[dt.date, float]) -> frozenset[dt.date]:
    weeks: dict[dt.date, dict[dt.date, float]] = defaultdict(dict)
    for day, total in days.items():
        weeks[_monday(day)][day] = total

    week_totals = {w: sum(d.values()) / len(d) * 7 for w, d in weeks.items()}
    median_week = statistics.median([week_totals[w] for w in sorted(week_totals)[-_RECENT_WEEKS:]])
    off = set()
    for w, week in weeks.items():
        weekdays = [v for d, v in week.items() if d.weekday() < 5]
        scale = statistics.median(weekdays) if weekdays else 0
        off.update(
            d
            for d, v in week.items()
            if week_totals[w] < median_week * _OFF_WEEK_FRACTION
            or (d.weekday() < 5 and v < scale * _OFF_DAY_FRACTION)
        )

    return frozenset(off)


def _week_shape(
    days: abc.Mapping[dt.date, abc.Mapping[int, float]], scale: float, typical: abc.Sequence[float]
) -> tuple[float, ...]:
    """Days missing from the week, left out or not yet seen, go as `typical` does, times `scale`.

    Filled this way, the shapes average (by weight) to the typical week at every hour, so its
    projection can't fall outside the range of theirs.
    """
    seen = {day.weekday() for day in days}
    hours = {i: v * scale for i, v in enumerate(typical) if i // 24 not in seen}
    for by_hour in days.values():
        hours.update(by_hour)
    total = sum(hours.values())

    return tuple(hours.get(i, 0) / total for i in range(HOURS))


def _overlaps(day: dt.date, span: tuple[float, float], tz: dt.tzinfo | None) -> bool:
    start = dt.datetime.combine(day, dt.time(), tz).timestamp()

    return start < span[1] and span[0] < start + 86400


def history(
    hourly: abc.Mapping[int, float],
    first_day: dt.date,
    today: dt.date,
    tz: dt.tzinfo | None,
    exclude: tuple[float, float] = (0, 0),
) -> History:
    """`hourly` maps each hour's start (epoch seconds) to its usage. Days from `first_day`, or
    the first day with usage if later, to yesterday count, with no usage counting as zero; hours inside `exclude` are treated as never
    seen, so a backtest can leave its own window out.
    """
    if hourly:
        first_day = max(first_day, _local(min(hourly), tz).date())
    by_day: dict[dt.date, dict[int, float]] = {
        first_day + _DAY * n: {} for n in range((today - first_day).days)
    }
    for epoch, value in hourly.items():
        t = _local(epoch, tz)
        if t.date() in by_day:
            hour = _hour_of_week(t)
            by_day[t.date()][hour] = by_day[t.date()].get(hour, 0) + value

    days = {day: sum(h.values()) for day, h in by_day.items() if not _overlaps(day, exclude, tz)}
    if not days:
        return History(None, {}, frozenset())

    off = _off_days(days)
    kept = [day for day in days if day not in off]
    sums, counts = [0.0] * HOURS, [0] * HOURS
    weekdays: dict[dt.date, list[float]] = defaultdict(list)
    for day in kept:
        if day.weekday() < 5:
            weekdays[_monday(day)].append(days[day])
    scales = {monday: statistics.mean(totals) for monday, totals in weekdays.items()}
    for day in kept:
        scale = scales.get(_monday(day), 0)
        if scale <= 0:
            continue

        for i in range(day.weekday() * 24, day.weekday() * 24 + 24):
            sums[i] += by_day[day].get(i, 0) / scale
            counts[i] += 1

    total = sum(s / c for s, c in zip(sums, counts, strict=True) if c)
    if len(kept) < _MIN_KEPT_DAYS or not all(counts) or total <= 0:
        return History(None, days, off)

    typical = [s / c for s, c in zip(sums, counts, strict=True)]
    weeks: dict[dt.date, dict[dt.date, dict[int, float]]] = defaultdict(dict)
    for day in kept:
        weeks[_monday(day)][day] = by_day[day]
    shapes = tuple(
        _week_shape(week, scales[monday], typical)
        for monday, week in sorted(weeks.items())
        if scales.get(monday, 0) > 0
    )

    return History(
        Curve(tuple(v / total for v in typical), shapes, tz, hourly),
        days,
        off,
    )


def share(weights: abc.Sequence[float], start: float, end: float, tz: dt.tzinfo | None) -> float:
    """The curve's mass from `start` to `end` (epoch seconds), counting partial hours."""
    total, t = 0.0, start
    while t < end:
        boundary = (t // 3600 + 1) * 3600
        total += weights[_hour_of_week(_local(t, tz))] * (min(end, boundary) - t) / 3600
        t = boundary

    return total


def time_at_share(
    weights: abc.Sequence[float], start: float, target: float, tz: dt.tzinfo | None
) -> float:
    """When the curve's mass from `start` reaches `target`; it may run past one week."""
    total, t = 0.0, start
    for _ in range(HOURS * 52):
        boundary = (t // 3600 + 1) * 3600
        rate = weights[_hour_of_week(_local(t, tz))] / 3600
        if rate and total + rate * (boundary - t) >= target:
            return t + (target - total) / rate

        total += rate * (boundary - t)
        t = boundary

    return t
