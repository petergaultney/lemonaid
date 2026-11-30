import argparse
import os
import sys

import pytest

import pith.lsp
from pith import location
from pith.lsp import cli, registry


def test_lsp_without_the_extra_names_it(monkeypatch, capsys) -> None:
    monkeypatch.setitem(sys.modules, "pith.lsp.server", None)
    monkeypatch.delattr(pith.lsp, "server", raising=False)

    with pytest.raises(SystemExit) as exited:
        cli._lsp(argparse.Namespace())

    assert exited.value.code == 2
    assert "lemonaid-inbox[lsp]" in capsys.readouterr().err


def test_editor_commands_without_a_server_exit_1(capsys, tmp_path) -> None:
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["editor", "open", str(tmp_path)])

    with pytest.raises(SystemExit) as exited:
        args.func(args)

    assert exited.value.code == 1
    assert "no editor server" in capsys.readouterr().err


def _open_in(monkeypatch, tmp_path, *, server_at: str, caller_at: str) -> list[dict]:
    """`lemonaid editor open` on a file outside the one server's root, with the server's
    terminal workspace and the caller's as given."""
    monkeypatch.setenv("PITH_STATE_DIR", str(tmp_path / "state"))
    registry.write(
        registry.Record(
            pid=os.getpid(),
            socket="/nowhere.sock",
            roots=(str(tmp_path / "repo"),),
            location=location.Location("tmux", "/tmp/tmux-1/default", server_at),
            started=1.0,
        )
    )
    monkeypatch.setattr(
        cli.location, "here", lambda: location.Location("tmux", "/tmp/tmux-1/default", caller_at)
    )
    asked: list[dict] = []
    monkeypatch.setattr(
        cli.registry, "request", lambda record, message: asked.append(message) or {"shown": True}
    )
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["editor", "open", str(tmp_path / "notes" / "guide.md")])
    with pytest.raises(SystemExit):
        args.func(args)
    return asked


def test_editor_open_outside_every_root_goes_to_the_editor_in_your_workspace(
    monkeypatch, tmp_path
) -> None:
    asked = _open_in(monkeypatch, tmp_path, server_at="tools", caller_at="tools")

    assert [message["path"] for message in asked] == [
        str((tmp_path / "notes" / "guide.md").resolve())
    ]


def test_editor_open_outside_every_root_refuses_an_editor_elsewhere(
    monkeypatch, capsys, tmp_path
) -> None:
    asked = _open_in(monkeypatch, tmp_path, server_at="notes", caller_at="tools")

    assert asked == []
    assert "none runs in your terminal workspace" in capsys.readouterr().err


def test_nvim_path_prints_the_client_plugin_directory(capsys) -> None:
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["editor", "nvim-path"])

    with pytest.raises(SystemExit) as exited:
        args.func(args)

    plugin = cli.pathlib.Path(capsys.readouterr().out.strip())
    assert exited.value.code == 0
    assert (plugin / "lsp" / "pith.lua").is_file()
    assert (plugin / "lua" / "pith" / "init.lua").is_file()


@pytest.mark.parametrize(
    ("focus", "caller_server", "switched"),
    [
        (True, "/tmp/tmux-1/default", True),
        (False, "/tmp/tmux-1/default", False),
        # another tmux server: switching there would move a client you aren't looking at
        (True, "/tmp/tmux-1/other", False),
    ],
)
def test_open_with_focus_takes_you_to_the_editor_s_tmux_pane(
    monkeypatch, tmp_path, focus, caller_server, switched
) -> None:
    monkeypatch.setenv("PITH_STATE_DIR", str(tmp_path / "state"))
    guide = tmp_path / "repo" / "guide.md"
    registry.write(
        registry.Record(
            pid=os.getpid(),
            socket="/nowhere.sock",
            roots=(str(tmp_path / "repo"),),
            location=location.Location("tmux", "/tmp/tmux-1/default", "work", pane="%7"),
            started=1.0,
        )
    )
    monkeypatch.setattr(cli.registry, "request", lambda record, message: {"shown": True})
    monkeypatch.setattr(
        cli.location, "here", lambda: location.Location("tmux", caller_server, "lma", pane="%2")
    )
    ran: list[list[str]] = []
    monkeypatch.setattr(location, "_output", lambda command: ran.append(command) or "")
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["editor", "open", str(guide), *(["--focus"] if focus else [])])

    with pytest.raises(SystemExit):
        args.func(args)

    assert ran == (
        [
            ["tmux", "switch-client", "-t", "%7"],
            ["tmux", "select-window", "-t", "%7"],
            ["tmux", "select-pane", "-t", "%7"],
        ]
        if switched
        else []
    )


@pytest.mark.parametrize(
    "caller",
    [
        location.Location("tmux", "/tmp/tmux-1/default", "lma"),  # a run-shell job: no pane
        location.Location("wezterm", "", "", pane="3"),  # no socket to tell instances apart
    ],
)
def test_focus_moves_nothing_for_a_caller_it_can_t_place(monkeypatch, caller) -> None:
    ran: list[list[str]] = []
    monkeypatch.setattr(location, "_output", lambda command: ran.append(command) or "")
    editor = location.Location(caller.front_end, caller.instance, "work", pane="7")

    moved = location.bring_forward(editor, caller)

    assert (moved, ran) == (False, [])
