import pytest

from lemonaid.usage import projection, settings

from .shared import MID, QUARTER, front_loaded, sample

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
