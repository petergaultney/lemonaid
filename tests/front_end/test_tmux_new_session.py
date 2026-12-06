"""A session lemonaid makes puts each window at base-index plus its slot."""

import subprocess

import pytest

from lemonaid.front_end.tmux import new_session, session


@pytest.fixture
def tmux(monkeypatch) -> list[list[str]]:
    """Every tmux command run, against a server with `base-index 1` whose only session,
    `feat-x`, has windows 1 and 2."""
    calls: list[list[str]] = []
    out = {
        "new-session": "@7\n",
        "new-window": "%9\n",
        "show-option": "1\n",
        "list-windows": "1\n2\n",
    }

    def run_tmux(args, socket=None, **kwargs):
        calls.append(list(args))
        failed = args[0] == "has-session"
        return subprocess.CompletedProcess(args, int(failed), out.get(args[0], ""), "")

    monkeypatch.setattr(new_session.command, "run", run_tmux)
    return calls


def _new_window(index: int, *environment: str) -> list[str]:
    return [
        "new-window",
        "-d",
        "-t",
        f"=feat-x:{index}",
        "-c",
        "/work/x",
        *environment,
        "-P",
        "-F",
        "#{pane_id}",
    ]


def test_a_created_session_puts_each_window_at_its_position(tmux, monkeypatch):
    monkeypatch.setattr(session.subprocess, "run", lambda *a, **kw: None)

    assert session.create_session(
        "feat-x",
        ["editor .", "claude", ""],
        "/work/x",
        attach=False,
        environments=[{}, {"LEMONAID_PROMPT": "hi"}],
    )

    assert ["send-keys", "-t", "=feat-x:1", "editor .", "Enter"] in tmux
    assert [call for call in tmux if call[0] == "new-window"] == [
        _new_window(2, "-e", "LEMONAID_PROMPT=hi"),
        _new_window(3),
    ]
    assert ["send-keys", "-t", "%9", "claude", "Enter"] in tmux
