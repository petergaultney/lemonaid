import shlex
import subprocess

import pytest

from lemonaid import handlers, system_open
from lemonaid.config import Config, InboxConfig
from lemonaid.inbox import openers


def _config(**commands: str) -> Config:
    return Config(inbox=InboxConfig(openers=openers.parse(commands)))


def test_a_row_names_an_opener_and_supplies_only_the_path(monkeypatch):
    ran: list[list[str]] = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda argv, **kw: ran.append(argv) or subprocess.CompletedProcess(argv, 0),
    )
    config = _config(editor="my-editor open {path} --focus")

    assert handlers.handle_notification({"opener": "editor", "path": "/notes/a b.md"}, config)
    assert ran == [["my-editor", "open", "/notes/a b.md", "--focus"]]


def test_under_names_the_lemon_the_row_is_drawn_under(monkeypatch):
    ran: list[list[str]] = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda argv, **kw: ran.append(argv) or subprocess.CompletedProcess(argv, 0),
    )
    config = _config(editor="my-editor {path} --lemon {under}")
    row = {"opener": "editor", "path": "/notes/a.md"}

    handlers.handle_notification({**row, "under": "claude:a"}, config)
    handlers.handle_notification(row, config)

    assert ran == [
        ["my-editor", "/notes/a.md", "--lemon", "claude:a"],
        ["my-editor", "/notes/a.md", "--lemon", ""],
    ]


def test_a_path_holding_a_placeholder_stays_as_it_is():
    found = openers.argv(
        {"editor": ("my-editor", "{path}", "{under}")},
        {"opener": "editor", "path": "/notes/{under}.md", "under": "claude:a"},
    )

    assert found == ["my-editor", "/notes/{under}.md", "claude:a"]


def test_a_failed_or_unknown_opener_falls_back_to_the_rows_uri(monkeypatch):
    ran: list[list[str]] = []

    def run(argv, **kw):
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 1 if argv[0] == "my-editor" else 0)

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(system_open, "succeeded", lambda uri, _: ran.append([uri]) or True)
    config = _config(editor="my-editor {path}")
    row = {"path": "/notes/a.md", "open_uri": "file:///notes/a.md"}

    assert handlers.handle_notification({**row, "opener": "editor"}, config)
    assert handlers.handle_notification({**row, "opener": "rm -rf"}, config)
    assert ran == [
        ["my-editor", "/notes/a.md"],
        ["file:///notes/a.md"],
        ["file:///notes/a.md"],
    ]


def test_an_opener_without_a_path_placeholder_is_ignored(capsys):
    assert openers.parse({"editor": "my-editor", "ok": "x {path}"}) == {"ok": ("x", "{path}")}
    assert "must be a command that uses {path}" in capsys.readouterr().err


def test_a_failed_opener_s_error_is_logged(monkeypatch, caplog):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda argv, **kw: subprocess.CompletedProcess(argv, 1, b"", b"marj editor: no editor\n"),
    )
    config = _config(editor="my-editor {path}")

    with caplog.at_level("WARNING"):
        handlers.handle_notification({"opener": "editor", "path": "/notes/a.md"}, config)

    assert "opener my-editor exited 1: marj editor: no editor" in caplog.text


@pytest.mark.parametrize("status", [0, 1], ids=["opened", "failed"])
def test_an_opener_s_output_that_isn_t_text_changes_nothing(tmp_path, status):
    opener = tmp_path / "opener"
    opener.write_text(f"#!/bin/sh\nprintf '\\377\\376' >&2\nexit {status}\n")
    opener.chmod(0o755)
    config = _config(editor=f"{shlex.quote(str(opener))} {{path}}")

    opened = openers.run(config.inbox.openers, {"opener": "editor", "path": "/notes/a.md"})

    assert opened is (status == 0)
