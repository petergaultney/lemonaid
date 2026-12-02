"""Interrupting a lemon through tmux sends one Escape, only to its own pane mid-turn."""

import subprocess
import types

import pytest

from lemonaid.inbox import db
from lemonaid.messages import autoresume_tmux, interrupt_tmux

_BUSY = "\u276f \n────\n  auto mode on · esc to interrupt\n"
_IDLE = "\u276f \n────\n  auto mode on\n"


def _row() -> db.Notification:
    return db.Notification(
        id=1,
        channel="claude:abc12345",
        message="",
        metadata={
            "tmux_socket": "/tmp/other.sock",
            "tty": "/dev/ttys5",
            "session_id": "abc12345-full",
        },
    )


@pytest.fixture
def tmux(monkeypatch) -> types.SimpleNamespace:
    seen = types.SimpleNamespace(calls=[], screen=_BUSY, running={"abc12345-full": {"/dev/ttys5"}})

    def run(argv, **kwargs):
        seen.calls.append(argv)
        out = seen.screen if argv[3] == "capture-pane" else ""
        return subprocess.CompletedProcess(argv, 0, out, "")

    monkeypatch.setattr(autoresume_tmux.subprocess, "run", run)
    monkeypatch.setattr(
        autoresume_tmux.navigation, "get_pane_for_tty", lambda tty, socket: ("work", "%3")
    )
    monkeypatch.setattr(autoresume_tmux.owners, "running", lambda: seen.running)
    return seen


def _keys(calls: list) -> list:
    return [argv[3:] for argv in calls if argv[3] == "send-keys"]


def test_a_turn_is_interrupted_with_one_escape_on_the_lemons_server(tmux):
    assert interrupt_tmux.interrupt(_row()) == ""
    assert _keys(tmux.calls) == [["send-keys", "-t", "%3", "Escape"]]
    assert all(argv[1:3] == ["-S", "/tmp/other.sock"] for argv in tmux.calls)


def test_an_idle_lemon_is_sent_nothing(tmux):
    tmux.screen = _IDLE

    assert interrupt_tmux.interrupt(_row()) == "pane %3 shows no turn to interrupt"
    assert _keys(tmux.calls) == []


def test_a_terminal_running_another_lemon_is_sent_nothing(tmux):
    tmux.running = {"other-lemon": {"/dev/ttys5"}}

    assert "another lemon" in interrupt_tmux.interrupt(_row())
    assert _keys(tmux.calls) == []
