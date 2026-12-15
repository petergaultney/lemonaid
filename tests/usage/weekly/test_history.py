import datetime as dt

import pytest

from lemonaid.usage import weekly

from .shared import MONDAY, UTC, epoch, today_after, working_weeks


def _curve(hours: dict[int, float], weeks: int) -> weekly.Curve:
    curve = weekly.history(hours, MONDAY, today_after(weeks), UTC).curve
    assert curve

    return curve


def test_a_regular_week_becomes_its_own_shape():
    curve = _curve(working_weeks(4), 4)

    assert sum(curve.weights) == pytest.approx(1)
    assert curve.weights[9] == pytest.approx(10 / 410)  # Monday 09:00, of 5 * 80 + 10
    assert curve.weights[3] == 0  # Monday 03:00
    assert curve.weights[6 * 24 + 10] == 0  # Sunday
    assert len(curve.weeks) == 4


def test_a_day_off_is_left_out_of_the_shape():
    hours = working_weeks(4)
    holiday = MONDAY + dt.timedelta(days=10)  # a Thursday
    for h in range(9, 17):
        hours[epoch(holiday, h)] = 0.5

    history = weekly.history(hours, MONDAY, today_after(4), UTC)

    assert history.off == {holiday}
    assert history.curve
    assert history.curve.weights == pytest.approx(_curve(working_weeks(4), 4).weights)
    assert len(history.curve.weeks) == 4
    for week in history.curve.weeks:  # the holiday is filled in from the other weeks
        assert week == pytest.approx(history.curve.weights)


def test_a_light_week_is_left_out_whole():
    hours = working_weeks(5)
    light = {h: v / 10 for h, v in working_weeks(1).items()}  # the first week, a tenth as busy
    history = weekly.history({**hours, **light}, MONDAY, today_after(5), UTC)

    assert history.off == {MONDAY + dt.timedelta(days=n) for n in range(7)}


def test_growth_from_week_to_week_does_not_change_the_shape():
    hours = {h: v * (1 + (h - epoch(MONDAY)) // (7 * 86400)) for h, v in working_weeks(4).items()}

    assert _curve(hours, 4).weights == pytest.approx(_curve(working_weeks(4), 4).weights)


def test_two_weeks_or_less_make_no_curve():
    history = weekly.history(working_weeks(2), MONDAY, MONDAY + dt.timedelta(days=13), UTC)

    assert history.curve is None
