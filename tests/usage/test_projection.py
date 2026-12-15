import datetime as dt
import zoneinfo

import pytest

from lemonaid.usage import pace, projection, samples, settings, weekly

from .shared import MID, MONDAY, QUARTER, WEEK_S, front_loaded, sample

_CONFIG = settings.UsageConfig()


def test_a_window_without_a_typical_week_has_no_projection():
    assert projection.projection(sample(60), MID, _CONFIG) is None


def test_the_paths_meet_at_the_current_use_and_end_at_each_projection():
    p = projection.projection(front_loaded(30), QUARTER, _CONFIG)

    assert p
    [now] = [q for q in p.points if q.at == QUARTER]
    assert (now.clock, now.week, now.low, now.high) == pytest.approx((30, 30, 30, 30))
    end = p.points[-1]
    assert (end.at, end.clock, end.week) == (p.end, pytest.approx(120), pytest.approx(60))
    assert (end.low, end.high) == pytest.approx((60, 120))
    assert len(p.points) == 169  # hourly, plus now


_DAY_S = 86400
_WEEKS = (  # usage per day, Monday first
    (30, 30, 40, 40, 40, 10, 5),
    (90, 90, 30, 30, 2, 10, 5),  # a heavy start, and a Friday light enough to be left out
    (60, 50, 50, 80, 90, 10, 5),
    (70, 80, 120, 40, 90, 40, 10),
)


def _window(weeks: tuple[tuple[float, ...], ...], used: float) -> samples.Sample:
    """A window from the Saturday of the last of `weeks`, which start on MONDAY."""
    hourly = {
        int(MONDAY + (w * 7 + d) * _DAY_S + h * 3600): total / 24
        for w, week in enumerate(weeks)
        for d, total in enumerate(week)
        for h in range(24)
    }
    first = dt.datetime.fromtimestamp(MONDAY, dt.UTC).date()
    today = first + dt.timedelta(weeks=len(weeks))
    curve = weekly.history(hourly, first, today, dt.UTC).curve
    assert curve

    return samples.Sample(used, int(MONDAY + len(weeks) * WEEK_S + 5 * _DAY_S), 10080, curve)


@pytest.mark.parametrize(
    "weeks",
    [
        _WEEKS,
        # the weekend of one week had no usage, so early in the window it projects nothing
        ((90, 90, 90, 90, 90, 0, 0), *[(50, 50, 50, 50, 50, 20, 20)] * 3),
    ],
)
def test_the_range_contains_the_typical_week_all_the_way_to_the_reset(weeks):
    s = _window(weeks, 22)
    start = s.resets_at - WEEK_S

    for hours in range(12, 168, 12):
        now = start + hours * 3600
        p = projection.projection(s, now, _CONFIG)
        at_reset = pace.pace(s, now, _CONFIG)

        assert p and at_reset and at_reset.projected_range
        for q in p.points:
            if q.at >= now:
                assert q.low - 1e-9 <= q.week <= q.high + 1e-9
        low, high = at_reset.projected_range
        assert low <= at_reset.projected_percent <= high
        end = p.points[-1]
        assert (end.low, end.week, end.high) == pytest.approx(
            (low, at_reset.projected_percent, high)
        )


@pytest.mark.parametrize("start", [dt.date(2026, 3, 2), dt.date(2026, 10, 26)])
def test_the_chart_ends_at_the_projection_when_the_window_crosses_a_clock_change(start):
    """From a Monday midnight, the spring window repeats the Monday 00:00 hour at its end, and the
    autumn one stops before the Sunday 23:00 hour."""
    tz = zoneinfo.ZoneInfo("America/New_York")
    even = tuple(1 / 21 if h % 24 in (0, 12, 23) else 0 for h in range(168))
    early = tuple(v * (1.5 if h < 72 else 0.625) for h, v in enumerate(even))
    begins = dt.datetime.combine(start, dt.time(), tz).timestamp()
    s = samples.Sample(40, int(begins + WEEK_S), 10080, weekly.Curve(even, (even, early), tz))
    now = begins + 72 * 3600

    p = projection.projection(s, now, _CONFIG)
    at_reset = pace.pace(s, now, _CONFIG)

    assert p and at_reset and at_reset.projected_range
    end = p.points[-1]
    assert (end.week, end.low, end.high) == pytest.approx(
        (at_reset.projected_percent, *at_reset.projected_range)
    )
