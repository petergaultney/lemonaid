import dataclasses
import datetime as dt

import pytest

from lemonaid.usage import color, overall, pace, settings, weekly

from .shared import WINDOW_S, sample

_CONFIG = settings.UsageConfig()
_THREE_PERCENT_IN = WINDOW_S * 0.03
_WEEK_S = 7 * 86400


@pytest.mark.parametrize(
    ("used", "now", "has_pace"),
    [
        (8, _THREE_PERCENT_IN, True),  # used past 5% counts however little has elapsed
        (5, _THREE_PERCENT_IN, False),
        (2, WINDOW_S * 0.05, True),  # 5% elapsed counts however little is used
        (8, 0, False),  # nothing elapsed, so no ratio
    ],
)
def test_a_window_has_a_pace_once_enough_is_used_or_elapsed(used, now, has_pace):
    s = sample(used)

    assert (pace.pace(s, now, _CONFIG) is not None) is has_pace
    assert (color.pace_ratio(s, now, _CONFIG) is not None) is has_pace


def test_an_early_heavy_window_sets_the_overall_pace():
    result = overall.overall(
        {"claude seven_day": sample(8)},
        _THREE_PERCENT_IN,
        settings.UsageConfig(overall_min_window_minutes=0),
    )

    assert result
    assert result.pace == pytest.approx(8 / 3)


def test_the_used_threshold_is_configurable():
    config = settings.parse({"pace_min_used_percent": 10})

    assert config.pace_min_used_percent == 10
    assert pace.pace(sample(8), _THREE_PERCENT_IN, config) is None


def test_a_typical_week_sets_elapsed_projection_and_range():
    s = dataclasses.replace(
        sample(30, resets_at=_WEEK_S),
        window_minutes=10080,
        curve=weekly.Curve(
            tuple([1 / 84] * 84 + [0] * 84),  # all usage in the first half of the week
            (tuple([1 / 84] * 84 + [0] * 84), tuple([1 / 168] * 168)),
            dt.UTC,
        ),
    )
    monday_start = dt.datetime(2026, 1, 5, tzinfo=dt.UTC).timestamp()
    s = dataclasses.replace(s, resets_at=int(monday_start + _WEEK_S))
    quarter = monday_start + _WEEK_S / 4

    p = pace.pace(s, quarter, _CONFIG)

    assert p
    assert p.elapsed_percent == pytest.approx(50)
    assert p.projected_percent == pytest.approx(60)
    assert p.projected_range == pytest.approx((60, 120))
    assert pace.clock_elapsed_percent(s, quarter) == pytest.approx(25)
