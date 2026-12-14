import pytest

from lemonaid.usage import level, weekly

from .shared import MONDAY, WEEK_S

_FLAT = tuple([1 / 168] * 168)
_START = MONDAY + WEEK_S


def _hours(start: float, count: int, per_hour: float) -> dict[int, float]:
    return {int(start + h * 3600): per_hour for h in range(count)}


def _curve(before: float, window: dict[int, float], through: float = 0) -> weekly.Curve:
    return weekly.Curve(_FLAT, (), None, {**_hours(MONDAY, 168, before), **window}, through)


@pytest.mark.parametrize(
    ("before", "expected"),
    [
        # a seventh of a week at 3/hour, and the week before's 168 counted as 0.3 of a week
        (1, (72 + 0.3 * 168) / (1 / 7 + 0.3) / (72 * 7)),
        (0, 1),  # nothing to compare the window with
    ],
)
def test_a_window_hotter_than_the_week_before_is_scaled_down(before, expected):
    curve = _curve(before, _hours(_START, 24, 3))

    assert level.factor(curve, _START, _START + 86400, _START + 86400) == pytest.approx(expected)


def test_hours_the_cache_has_not_seen_run_at_the_blended_level():
    """A cache that saw a quiet first day says little about a live rate that has since recovered:
    the hours after it are taken at the blended level, not the cached day's."""
    curve = _curve(1, _hours(_START, 24, 2 / 24))
    now = _START + 47 * 3600
    blended = (2 + 0.3 * 168) / (1 / 7 + 0.3)
    so_far = 2 + (47 - 24) / 168 * blended

    assert level.factor(curve, _START, _START + 86400, now) == pytest.approx(
        47 / 168 * blended / so_far
    )


def test_an_hour_the_cache_was_built_in_counts_up_to_the_build():
    curve = _curve(1, {int(_START + 23 * 3600): 4})
    blended = (4 + 0.3 * 168) / (23.5 / 168 + 0.3)
    so_far = 4 + 1.5 / 168 * blended

    assert level.factor(curve, _START, _START + 23.5 * 3600, _START + 25 * 3600) == pytest.approx(
        25 / 168 * blended / so_far
    )


def test_a_cache_that_saw_no_usage_in_the_window_says_nothing():
    curve = _curve(1, {int(_START + 23 * 3600): 4})

    assert level.factor(curve, _START, _START + 23 * 3600, _START + 25 * 3600) == 1
