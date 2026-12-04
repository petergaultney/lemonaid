"""A command opened beside a lemon on a private tmux server, and a pane brought forward."""

import json
import time

import pytest

from lemonaid.front_end import interface
from lemonaid.front_end.tmux import beside
from tests.go.shared_tmux import _query, _record


def _windows(server):
    return _query(server, "list-windows", "-t", "source", "-F", "#{window_index}|#{window_active}")


def test_the_command_runs_in_a_new_window_right_after_the_lemons_in_the_background(
    server, tmp_path
):
    lemon = _record(server, "source:0")
    _query(server, "new-window", "-d", "-t", "source:1")

    ran_in = tmp_path / "ran-in"
    command = ["sh", "-c", 'pwd -P > "$1"; exec sleep 30', "sh", str(ran_in)]  # says where it ran

    opened, error = beside.run_beside(lemon.metadata, command, tmp_path)

    assert (opened, error) == (
        interface.Opened("tmux window source:1", server[2], opened.pane),
        "",
    )
    assert _windows(server) == "0|1\n1|0\n2|0"
    for _ in range(100):
        if ran_in.exists() and ran_in.read_text():
            break
        time.sleep(0.02)
    assert ran_in.read_text().strip() == str(tmp_path.resolve())


def test_a_lone_argument_is_a_program_not_a_shell_line(server, tmp_path):
    lemon = _record(server, "source:0")
    _query(server, "set-option", "-g", "remain-on-exit", "on")

    opened, _ = beside.run_beside(lemon.metadata, ["sleep 30"], tmp_path)

    dead = _query(server, "display-message", "-p", "-t", opened.pane, "#{pane_dead}")
    for _ in range(100):
        if dead == "1":
            break
        dead = _query(server, "display-message", "-p", "-t", opened.pane, "#{pane_dead}")
    assert dead == "1"


def test_a_lemon_whose_pane_is_gone_gets_no_window(server, tmp_path):
    _query(server, "new-window", "-d", "-t", "source:1")
    lemon = _record(server, "source:1")
    _query(server, "kill-window", "-t", "source:1")

    opened, error = beside.run_beside(lemon.metadata, ["sleep", "30"], tmp_path)

    assert opened is None
    assert error.startswith("Can't find the lemon's tmux pane")
    assert _windows(server) == "0|1"


def test_focus_switches_the_callers_client_to_the_pane(server, clients, monkeypatch, tmp_path):
    caller = _query(server, "display-message", "-p", "-t", "source:0", "#{pane_id}")
    _query(server, "new-session", "-d", "-s", "editor")
    pane = _query(server, "display-message", "-p", "-t", "editor:0", "#{pane_id}")
    clients("source")
    monkeypatch.setenv("TMUX", f"{server[2]},1,0")
    monkeypatch.setenv("TMUX_PANE", caller)

    refused = beside.focus(server[2], pane)

    assert refused == ""
    assert _query(server, "list-clients", "-F", "#{session_name}|#{pane_id}") == f"editor|{pane}"


def test_focus_refuses_a_pane_on_another_server(server, clients, monkeypatch):
    caller = _query(server, "display-message", "-p", "-t", "source:0", "#{pane_id}")
    clients("source")
    monkeypatch.setenv("TMUX", f"{server[2]},1,0")
    monkeypatch.setenv("TMUX_PANE", caller)

    refused = beside.focus("/elsewhere/tmux.sock", "%0")

    assert refused == "you aren't in a pane of that tmux server"
    assert _query(server, "list-clients", "-F", "#{pane_id}") == caller


def test_focus_refuses_a_caller_outside_any_pane(server, monkeypatch):
    monkeypatch.setenv("TMUX", f"{server[2]},1,0")
    monkeypatch.delenv("TMUX_PANE", raising=False)

    assert beside.focus(server[2], "%0") == "you aren't in a pane of that tmux server"


def test_a_window_linked_into_another_session_opens_beside_the_lemon_in_its_own(
    server, clients, tmp_path
):
    _query(server, "new-session", "-d", "-s", "lemon")
    lemon = _record(server, "lemon:0")
    _query(server, "link-window", "-s", "lemon:0", "-t", "source:1")
    clients("source")  # tmux resolves a bare window through the session a client shows

    opened, _ = beside.run_beside(lemon.metadata, ["sleep", "30"], tmp_path)

    assert opened.where == "tmux window lemon:1"


def test_focus_never_moves_a_client_showing_another_session(server, clients, monkeypatch):
    _query(server, "new-session", "-d", "-s", "lonely")
    caller = _query(server, "display-message", "-p", "-t", "lonely:0", "#{pane_id}")
    shown = _query(server, "display-message", "-p", "-t", "source:0", "#{pane_id}")
    _query(server, "new-session", "-d", "-s", "editor")
    pane = _query(server, "display-message", "-p", "-t", "editor:0", "#{pane_id}")
    clients("source")
    monkeypatch.setenv("TMUX", f"{server[2]},1,0")
    monkeypatch.setenv("TMUX_PANE", caller)

    refused = beside.focus(server[2], pane)

    assert refused.startswith("no single tmux client shows your pane")
    assert _query(server, "list-clients", "-F", "#{pane_id}") == shown


def test_semicolons_reach_the_command_as_they_are(server, tmp_path):
    lemon = _record(server, "source:0")
    got = tmp_path / "argv"
    recorder = [
        "python3",
        "-c",
        "import sys, json; open(sys.argv[1], 'w').write(json.dumps(sys.argv[2:]))",
    ]
    args = [";", "x;", r"\;", r"x\;", ";;", "{", "}", "#{pane_id}"]

    beside.run_beside(lemon.metadata, [*recorder, str(got), *args], tmp_path)

    for _ in range(100):
        if got.exists() and got.read_text():
            break
        time.sleep(0.02)
    assert json.loads(got.read_text()) == args


def test_a_semicolon_runs_no_tmux_command(server, tmp_path):
    lemon = _record(server, "source:0")

    beside.run_beside(
        lemon.metadata, ["sleep", "2", ";", "set-option", "-g", "@changed", "yes"], tmp_path
    )

    assert _query(server, "show-options", "-gqv", "@changed") == ""


@pytest.mark.parametrize("name", ["odd;", "C#", "a#{session_name}b"])
def test_a_directory_tmux_would_read_otherwise_is_where_it_runs(server, tmp_path, name):
    lemon = _record(server, "source:0")
    directory = tmp_path / name
    directory.mkdir()
    ran_in = tmp_path / "ran-in"
    command = ["sh", "-c", 'pwd -P > "$1"; exec sleep 30', "sh", str(ran_in)]

    beside.run_beside(lemon.metadata, command, directory)

    for _ in range(100):
        if ran_in.exists() and ran_in.read_text():
            break
        time.sleep(0.02)
    assert ran_in.read_text().strip() == str(directory.resolve())
