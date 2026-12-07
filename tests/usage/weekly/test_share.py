import datetime as dt

import pytest

from lemonaid.usage import weekly

from .shared import MONDAY, UTC, epoch, today_after, working_weeks


def _weights():
    curve = weekly.history(working_weeks(4), MONDAY, today_after(4), UTC).curve
    assert curve

    return curve.weights


def test_a_whole_week_from_any_start_is_all_of_it():
    start = epoch(MONDAY + dt.timedelta(days=2), 13) + 1800

    assert weekly.share(_weights(), start, start + 7 * 86400, UTC) == pytest.approx(1)


def test_a_partial_hour_counts_its_part():
    weights = _weights()
    nine = epoch(MONDAY, 9)

    assert weekly.share(weights, nine, nine + 900, UTC) == pytest.approx(weights[9] / 4)


def test_time_at_share_undoes_share():
    weights, start = _weights(), epoch(MONDAY + dt.timedelta(days=2), 10)
    later = weekly.time_at_share(weights, start, 0.3, UTC)

    assert weekly.share(weights, start, later, UTC) == pytest.approx(0.3)
