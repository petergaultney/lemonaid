"""`lemon open-beside` finds the lemon and its front end, and reports what that front end did;
the front end here records what it is asked to do."""

import argparse
import dataclasses
import json

import pytest

from lemonaid.front_end import beside_cli, interface, pick
from lemonaid.inbox import db


def _run(*words):
    parser = argparse.ArgumentParser()
    beside_cli.add_parser(parser.add_subparsers())
    args = parser.parse_args(["open-beside", *words])
    args.func(args)


def _lemon(*, switch_source="tmux", cwd=""):
    with db.connect() as conn:
        db.add(conn, "codex:work", "", switch_source=switch_source, metadata={"cwd": cwd})


@dataclasses.dataclass
class _Asked:
    """What the tmux front end was asked: ("run", command, directory) and ("focus", instance,
    pane), and what its focus answers."""

    calls: list = dataclasses.field(default_factory=list)
    focus_refusal: str = ""


@pytest.fixture
def asked(monkeypatch):
    asked = _Asked()

    def run_beside(metadata, command, directory):
        asked.calls.append(("run", list(command), directory))
        return interface.Opened("tmux window work:5", "/s", "%9"), ""

    def focus(instance, pane):
        asked.calls.append(("focus", instance, pane))
        return asked.focus_refusal

    tmux = dataclasses.replace(pick.named("tmux"), run_beside=run_beside, focus=focus)
    monkeypatch.setattr(pick, "named", lambda name: tmux if name == "tmux" else None)
    return asked


def test_the_command_runs_in_the_lemons_directory_by_default(asked, capsys, tmp_path):
    _lemon(cwd=str(tmp_path))

    _run("codex:work", "--", "nvim", "-c", "set nu", "notes.md")

    assert asked.calls == [("run", ["nvim", "-c", "set nu", "notes.md"], tmp_path)]
    assert capsys.readouterr().out == "opened tmux window work:5\n"


def test_cwd_names_another_directory(asked, tmp_path):
    _lemon(cwd="/nowhere")

    _run("codex:work", "--cwd", str(tmp_path), "--", "nvim")

    assert asked.calls == [("run", ["nvim"], tmp_path)]


def test_focus_brings_the_new_pane_forward(asked, tmp_path):
    _lemon(cwd=str(tmp_path))

    _run("codex:work", "--focus", "--", "nvim")

    assert asked.calls[1:] == [("focus", "/s", "%9")]


def test_a_refused_focus_is_a_warning_since_the_window_is_open(asked, capsys, tmp_path):
    _lemon(cwd=str(tmp_path))
    asked.focus_refusal = "you aren't in a pane of that tmux server"

    _run("codex:work", "--focus", "--", "nvim")

    assert capsys.readouterr().err == (
        "Warning: not brought forward: you aren't in a pane of that tmux server\n"
    )


@pytest.mark.parametrize(
    "lemon, message",
    [
        ({"switch_source": "cmux"}, "can't open a window beside a lemon in cmux"),
        ({"cwd": "/no/such/dir"}, "No directory /no/such/dir"),
    ],
    ids=["front end without it", "missing directory"],
)
def test_nothing_opens_where_it_cant(asked, capsys, tmp_path, lemon, message):
    _lemon(**lemon)

    with pytest.raises(SystemExit) as exited:
        _run("codex:work", "--", "nvim")

    assert exited.value.code == 1
    assert message in capsys.readouterr().err
    assert asked.calls == []


def test_an_unknown_lemon_opens_nothing(asked, capsys):
    with pytest.raises(SystemExit):
        _run("codex:nobody", "--", "nvim")

    assert "Expected one attached lemon for 'codex:nobody'" in capsys.readouterr().err
    assert asked.calls == []


def _where(*words):
    parser = argparse.ArgumentParser()
    beside_cli.add_parser(parser.add_subparsers())
    args = parser.parse_args(["where", *words])
    args.func(args)


def test_where_gives_the_lemons_recorded_location_as_json(capsys):
    with db.connect() as conn:
        db.add(
            conn,
            "codex:work",
            "",
            switch_source="tmux",
            metadata={
                "tty": "/dev/ttys5",
                "tmux_socket": "/tmp/tmux-1/default",
                "tmux_session": "work",
                "tmux_window": 4,
                "tmux_pane_identity": ["%12", 1700000000],
            },
        )

    _where("codex:work", "--json")

    assert json.loads(capsys.readouterr().out) == {
        "front_end": "tmux",
        "instance": "/tmp/tmux-1/default",
        "workspace": "work",
        "slot": "4",
        "pane": "%12",
        "tty": "/dev/ttys5",
    }


def test_where_names_only_what_is_recorded(capsys):
    _lemon(switch_source="cmux")

    _where("codex:work")

    assert capsys.readouterr().out == "front_end cmux\n"
