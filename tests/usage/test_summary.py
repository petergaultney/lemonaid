from lemonaid.usage import settings, summary

from .shared import QUARTER, front_loaded


def test_a_typical_week_line_shows_the_clock_pace_and_projection_too():
    [line] = summary.lines(
        {"claude seven_day": front_loaded(30)}, QUARTER, settings.UsageConfig(), False
    )

    assert "30% used (pace 0.60x, clock 1.20x)" in line
    assert "typical-week elapsed 50% (clock 25%)" in line
    assert "projected 60% at reset (past weeks 60-120%, clock 120%)" in line
