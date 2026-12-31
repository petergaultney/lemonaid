"""A WezTerm that cannot answer is not a pane that is gone, and must not end the watcher's pass."""

import json
import subprocess

import pytest

from lemonaid import config, handlers
from lemonaid.front_end import wezterm
from lemonaid.front_end.wezterm import adapter
from lemonaid.lemon_watchers import watcher


def _wezterm_raises(monkeypatch, error: Exception) -> None:
    def _run(argv, **kwargs):
        raise error

    monkeypatch.setattr(subprocess, "run", _run)


def _wezterm_prints(monkeypatch, stdout: str) -> None:
    def _run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", _run)


_UNAVAILABLE = [
    pytest.param(FileNotFoundError(2, "No such file or directory", "wezterm"), id="not-installed"),
    pytest.param(subprocess.CalledProcessError(1, ["wezterm"]), id="failed"),
]


@pytest.mark.parametrize("error", _UNAVAILABLE)
def test_existence_is_unknown_when_wezterm_cannot_answer(monkeypatch, error):
    _wezterm_raises(monkeypatch, error)

    assert handlers.check_pane_exists_by_tty("/dev/ttys001", "wezterm") is None


def test_existence_is_unknown_when_wezterm_prints_no_json(monkeypatch):
    _wezterm_prints(monkeypatch, "")

    assert handlers.check_pane_exists_by_tty("/dev/ttys001", "wezterm") is None


@pytest.mark.parametrize(("tty", "exists"), [("/dev/ttys001", True), ("/dev/ttys002", False)])
def test_existence_is_known_when_wezterm_answers(monkeypatch, tty, exists):
    pane = {"tty_name": "/dev/ttys001", "workspace": "work", "pane_id": 0}
    _wezterm_prints(monkeypatch, json.dumps([pane]))

    assert handlers.check_pane_exists_by_tty(tty, "wezterm") is exists


@pytest.mark.parametrize("error", _UNAVAILABLE)
def test_the_archiver_keeps_a_row_it_cannot_check(monkeypatch, error):
    _wezterm_raises(monkeypatch, error)
    monkeypatch.setattr(watcher, "is_process_running_on_tty", lambda tty, name="claude": True)
    row = ("claude:a", "session-a", "/work", 0.0, True, "/dev/ttys001", "", "wezterm")
    archived: list[str] = []

    watcher._archive_stale_sessions(
        [row],
        lambda channel, reason: archived.append(channel),
        sockets={},
        pane_locations={},
    )

    assert archived == []


@pytest.mark.parametrize("error", _UNAVAILABLE)
def test_show_falls_back_to_the_recorded_pane(monkeypatch, error):
    _wezterm_raises(monkeypatch, error)
    switched: list[tuple[str, int]] = []

    def _switch(workspace: str, pane_id: int) -> bool:
        switched.append((workspace, pane_id))
        return True

    monkeypatch.setattr(wezterm.navigation, "switch_to_pane", _switch)
    metadata = {"tty": "/dev/ttys001", "workspace": "work", "pane_id": 3}
    by_tty = config.Config(wezterm=config.WeztermConfig(resolve_pane="tty"))

    assert adapter.show(metadata, by_tty)
    assert switched == [("work", 3)]
