import pytest

from lemonaid.usage import settings, table

from .shared import MID, QUARTER, WINDOW_S, front_loaded, sample

_CONFIG = settings.UsageConfig()


def test_rows_are_worst_pace_first_with_unjudgeable_last():
    current = {
        "a": sample(40),
        "b": sample(80),
        "c": sample(5, WINDOW_S * 1.49),  # 1% elapsed: too early to judge
    }

    assert [r.window for r in table.rows(current, MID, _CONFIG)] == ["b", "a", "c"]


def test_row_carries_usage_and_pace():
    [row] = table.rows({"a": sample(60)}, MID, _CONFIG)

    assert (row.used_percent, row.pace) == (60, 1.2)


def test_a_typical_week_row_keeps_the_clock_figures_beside_its_own():
    [row] = table.rows({"claude seven_day": front_loaded(30)}, QUARTER, _CONFIG)

    assert (row.pace, row.elapsed_percent) == pytest.approx((1.2, 25))
    assert row.week
    assert (row.week.pace, row.week.elapsed_percent) == pytest.approx((0.6, 50))
    assert table.projected_cell(row.week) == "60% (60-120%)"


def test_rows_sort_by_the_typical_week_pace_where_there_is_one():
    current = {"week": front_loaded(30), "clock": sample(40, QUARTER + MID)}  # pace 0.8

    assert [r.window for r in table.rows(current, QUARTER, _CONFIG)] == ["clock", "week"]
