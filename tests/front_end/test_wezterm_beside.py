"""A command opened beside a lemon in WezTerm, and a pane brought forward, with `wezterm cli`
replaced by a record of what was asked of it."""

import subprocess

import pytest

from lemonaid.front_end import interface
from lemonaid.front_end.wezterm import beside, client, navigation

_LEMON = {
    "tty": "/dev/ttys6",
    "wezterm_pane": 9,
    "wezterm_workspace": "feat-x",
    "wezterm_socket": "/gui/sock",
}


@pytest.fixture
def wezterm(monkeypatch):
    """The `wezterm cli` calls made, as (args, socket); WezTerm lists panes 9 and 12."""
    calls = []

    def run(args, socket=None):
        calls.append((list(args), socket))
        if args[0] == "spawn":
            return subprocess.CompletedProcess(args, 0, "12\n", "")
        return subprocess.CompletedProcess(args, 1, "", "unexpected")

    monkeypatch.setattr(client, "run", run)
    monkeypatch.setattr(
        client,
        "panes",
        lambda socket=None: [
            {"pane_id": 9, "workspace": "feat-x"},
            {"pane_id": 12, "workspace": "feat-x"},
        ],
    )
    return calls


def test_the_command_runs_in_a_new_tab_of_the_lemons_window(wezterm, tmp_path):
    opened, error = beside.run_beside(_LEMON, ["nvim", "notes.md"], tmp_path)

    assert (opened, error) == (
        interface.Opened("WezTerm pane 12 in workspace feat-x", "/gui/sock", "12"),
        "",
    )
    assert wezterm == [
        (["spawn", "--pane-id", "9", "--cwd", str(tmp_path), "--", "nvim", "notes.md"], "/gui/sock")
    ]


def test_a_lemon_whose_pane_wezterm_doesnt_list_gets_no_tab(wezterm, tmp_path):
    opened, error = beside.run_beside({**_LEMON, "wezterm_pane": 4}, ["nvim"], tmp_path)

    assert (opened, error) == (None, "Can't find the lemon's WezTerm pane")
    assert wezterm == []


@pytest.fixture
def switched(monkeypatch):
    calls = []
    monkeypatch.setattr(
        navigation,
        "switch_to_pane",
        lambda workspace, pane: calls.append((workspace, pane)) or True,
    )
    return calls


def test_focus_switches_the_callers_window_to_the_panes_workspace(wezterm, switched, monkeypatch):
    monkeypatch.setenv("WEZTERM_PANE", "3")
    monkeypatch.setenv(client.SOCKET_ENV, "/gui/sock")

    refused = beside.focus("/gui/sock", "12")

    assert refused == ""
    assert switched == [("feat-x", 12)]


@pytest.mark.parametrize(
    "caller",
    [{"WEZTERM_PANE": "3", client.SOCKET_ENV: "/other/gui"}, {client.SOCKET_ENV: "/gui/sock"}],
    ids=["another instance", "outside any pane"],
)
def test_focus_refuses_a_caller_outside_the_panes_instance(wezterm, switched, monkeypatch, caller):
    for variable in ("WEZTERM_PANE", client.SOCKET_ENV):
        monkeypatch.delenv(variable, raising=False)
    for variable, value in caller.items():
        monkeypatch.setenv(variable, value)

    refused = beside.focus("/gui/sock", "12")

    assert refused == "you aren't in a pane of that WezTerm instance"
    assert switched == []


def test_a_lemon_with_no_recorded_instance_gets_no_tab(wezterm, tmp_path):
    without_socket = {key: value for key, value in _LEMON.items() if key != "wezterm_socket"}

    opened, error = beside.run_beside(without_socket, ["nvim"], tmp_path)

    assert (opened, error) == (None, "No WezTerm instance is recorded for the lemon")
    assert wezterm == []
