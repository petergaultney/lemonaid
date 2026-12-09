"""A bookmark's direct jumps refuse a pane on a server other than the one it was marked on."""

import subprocess

import pytest

from lemonaid import go
from lemonaid.front_end.tmux import recorded_pane
from lemonaid.inbox import db

_PANES = "%7|/dev/target|work|100|90|$2"


def _row(pid: str) -> db.Notification:
    return db.Notification(
        id=1,
        channel="mark:abc",
        message="",
        switch_source="tmux",
        metadata={
            "tty": "/dev/target",
            "tmux_socket": "/test/socket",
            "tmux_session_order": [100, 90, 2],
            "tmux_pane_identity": ["%7", 90],
            "tmux_server_pid": pid,
        },
    )


def _tmux(*args: str) -> str:
    return "4242" if "#{pid}" in args else _PANES


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(go, "_tmux", lambda command, *args: _tmux(*args))
    monkeypatch.setattr(
        recorded_pane.navigation, "current_socket", lambda: "/test/socket", raising=True
    )
    monkeypatch.setattr(
        recorded_pane.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, _tmux(*argv) + "\n", ""),
    )


def test_the_marked_server_is_jumped_to(server):
    row = _row("4242")
    assert go._pane([], row) == "%7"
    assert go.jump_problems([row]) == {}
    assert recorded_pane.locate(row.metadata) == ("work", "%7")


def test_a_replacement_server_with_the_same_pane_identity_is_refused(server):
    row = _row("1111")
    with pytest.raises(LookupError, match="replaced"):
        go._pane([], row)
    assert "replaced" in go.jump_problems([row])[row.channel]
    assert recorded_pane.locate(row.metadata) == (None, None)
