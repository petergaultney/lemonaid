"""Clearing a draft from a lemon's composer types only backspaces, and never into a dialog."""

import subprocess
import types

import pytest

from lemonaid.inbox import db
from lemonaid.messages import autoresume_tmux, draft_tmux

_RULE = "────────"


def _claude(typed: str) -> str:
    return f"⏺ Done.\n\n{_RULE}\n\u276f\xa0{typed}\n{_RULE}\n  status\n"


def _row() -> db.Notification:
    return db.Notification(
        id=1,
        channel="claude:abc12345",
        message="",
        metadata={"tmux_socket": "/tmp/other.sock", "tty": "/dev/ttys5", "session_id": "abc12345"},
    )


@pytest.fixture
def pane(monkeypatch) -> types.SimpleNamespace:
    """A pane whose composer holds `typed`; backspaces delete from its end."""
    seen = types.SimpleNamespace(calls=[], typed="", dialog=False)

    def run(argv, **kwargs):
        seen.calls.append(argv[3:])
        if argv[3] == "send-keys" and argv[-1] == "BSpace":
            seen.typed = seen.typed[: max(0, len(seen.typed) - int(argv[-2]))]
        screen = "Do you want to proceed?\n\u276f 1. Yes\n" if seen.dialog else _claude(seen.typed)
        return subprocess.CompletedProcess(argv, 0, screen if argv[3] == "capture-pane" else "", "")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(draft_tmux.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        autoresume_tmux.navigation, "get_pane_for_tty", lambda tty, socket: ("work", "%3")
    )
    monkeypatch.setattr(autoresume_tmux.owners, "running", lambda: {"abc12345": {"/dev/ttys5"}})
    return seen


def test_clear_backspaces_the_draft_away(pane):
    pane.typed = "/effort medium"

    assert draft_tmux.clear(_row()) == ""
    assert pane.typed == ""
    assert ["send-keys", "-t", "%3", "End"] in pane.calls


def test_clear_of_an_empty_composer_types_nothing(pane):
    assert draft_tmux.clear(_row()) == ""
    assert not [call for call in pane.calls if call[0] == "send-keys"]


def test_clear_never_types_into_a_dialog(pane):
    pane.dialog = True

    assert "won't type into it" in draft_tmux.clear(_row())
    assert not [call for call in pane.calls if call[0] == "send-keys"]


def test_shown_reads_the_draft(pane):
    pane.typed = "half a thought"

    assert draft_tmux.shown(_row()) == "half a thought"
