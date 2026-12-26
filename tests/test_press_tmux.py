"""Pressing keys checks that the pane still runs the lemon, but not before every key."""

import pytest

from lemonaid.front_end import interface
from lemonaid.inbox import db
from lemonaid.messages import autoresume_tmux, press_tmux


@pytest.fixture
def checks(monkeypatch):
    seen = []
    monkeypatch.setattr(press_tmux, "_trusted", {})
    monkeypatch.setattr(press_tmux, "_foreground", lambda row, holds: True)
    monkeypatch.setattr(autoresume_tmux, "pane_of", lambda row: "%1")
    monkeypatch.setattr(autoresume_tmux, "press", lambda row, pane, *keys: True)

    def typable(row):
        seen.append(row.channel)
        return "%1", ""

    monkeypatch.setattr(autoresume_tmux, "typable", typable)
    return seen


def _row() -> db.Notification:
    with db.connect() as conn:
        db.register_working(conn, "claude:keys", "", name="keys", switch_source="tmux")
        row = db.get_by_channel(conn, "claude:keys", unread_only=False)
    assert row is not None
    return row


def test_one_check_covers_the_keys_that_follow_it_closely(checks):
    row = _row()

    for key in ("1", "2", "Enter"):
        assert press_tmux.press(row, [interface.Press(key)]) == ""

    assert checks == ["claude:keys"]


def test_a_check_is_made_again_once_its_trust_has_lapsed(checks, monkeypatch):
    row = _row()
    monkeypatch.setattr(press_tmux, "_TRUST_SECONDS", 0)

    for key in ("1", "2"):
        press_tmux.press(row, [interface.Press(key)])

    assert checks == ["claude:keys"] * 2


def test_a_pane_that_moved_is_checked_again(checks, monkeypatch):
    row = _row()
    press_tmux.press(row, [interface.Press("1")])
    monkeypatch.setattr(autoresume_tmux, "pane_of", lambda row: "%2")

    press_tmux.press(row, [interface.Press("2")])

    assert checks == ["claude:keys"] * 2


def test_a_lemon_that_left_the_pane_is_checked_in_full_at_once(checks, monkeypatch):
    row = _row()
    press_tmux.press(row, [interface.Press("1")])
    monkeypatch.setattr(press_tmux, "_foreground", lambda row, holds: False)

    refused = press_tmux.press(row, [interface.Press("2")])

    assert checks == ["claude:keys"] * 2
    assert "foreground" in refused


def test_a_full_check_alone_does_not_approve_a_lemon_that_lost_the_foreground(checks, monkeypatch):
    row = _row()
    monkeypatch.setattr(press_tmux, "_foreground", lambda row, holds: False)

    assert "foreground" in press_tmux.press(row, [interface.Press("1")])
