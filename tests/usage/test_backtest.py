import datetime as dt

from lemonaid.usage import backtest

from .weekly.shared import MONDAY, UTC, epoch, today_after, working_weeks


def test_a_regular_week_is_predicted_better_by_its_curve_than_by_the_clock():
    start = epoch(MONDAY + dt.timedelta(days=16), 10)  # a Wednesday, two weeks in
    score = backtest.score(working_weeks(5), start, MONDAY, today_after(5), UTC, frozenset())

    assert score
    assert score.curve < 1 < score.clock
    assert score.projected.curve < score.projected.clock


def test_a_window_with_days_off_is_not_scored():
    start = epoch(MONDAY + dt.timedelta(days=16), 10)
    off = {MONDAY + dt.timedelta(days=17), MONDAY + dt.timedelta(days=18)}

    assert backtest.score(working_weeks(5), start, MONDAY, today_after(5), UTC, off) is None
