import dataclasses

import pytest

from lemonaid.config import load_config
from lemonaid.grove.window import usage
from lemonaid.usage import samples

from ...usage.shared import QUARTER, front_loaded

NOW = 1_800_000_000


def test_usage_rows_carry_the_inbox_figures_and_colors_worst_pace_first(monkeypatch):
    week, five = 7 * 24 * 60, 5 * 60
    monkeypatch.setattr(
        samples,
        "current_samples",
        lambda config: {
            "claude five_hour": samples.Sample(10, NOW + five * 60 // 2, five),
            "claude seven_day": samples.Sample(60, NOW + week * 60 // 2, week),
        },
    )

    view = usage.view(load_config(), NOW)
    rows = view["rows"]

    assert [r["window"] for r in rows] == ["claude seven_day", "claude five_hour"]
    assert rows[0]["used"] == "60%" and rows[0]["elapsed"] == "50%" and rows[0]["pace"] == "1.20x"
    assert all(r["usedColor"].startswith("#") and r["paceColor"].startswith("#") for r in rows)
    assert view["charts"] == [] and rows[0]["week"] is None


def test_a_typical_week_window_adds_its_figures_and_a_chart(monkeypatch):
    monkeypatch.setattr(
        samples, "current_samples", lambda config: {"claude seven_day": front_loaded(30)}
    )
    config = load_config()
    config = dataclasses.replace(config, usage=dataclasses.replace(config.usage, weekly_curve=True))

    view = usage.view(config, QUARTER)
    [row], [chart] = view["rows"], view["charts"]

    assert view["weeklyCurve"]
    assert (row["pace"], row["elapsed"]) == ("1.20x", "25%")
    assert row["week"]["pace"]["text"] == "0.60x" and row["week"]["projected"] == "60% (60-120%)"
    assert chart["window"] == "claude seven_day"
    assert chart["points"][-1][1:3] == pytest.approx([120, 60])


def test_unreadable_usage_shows_no_rows(monkeypatch):
    def broken(config):
        raise OSError("gone")

    monkeypatch.setattr(samples, "current_samples", broken)

    assert usage.view(load_config(), NOW)["rows"] == []


def test_the_cached_view_is_none_until_a_read_and_then_has_its_rows(monkeypatch):
    monkeypatch.setattr(
        samples, "current_samples", lambda config: {"claude seven_day": front_loaded(30)}
    )

    assert usage.cached_view(load_config(), NOW) is None

    fresh = usage.view(load_config(), NOW)

    assert usage.cached_view(load_config(), NOW) == fresh
