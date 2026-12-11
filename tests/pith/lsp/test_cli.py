import argparse
import json
import os
import pathlib
import subprocess
import sys
import typing as ty

import pytest

import pith.lsp
from pith import location
from pith.comments import edits, notice
from pith.lsp import cli, registry

from ..conftest import terminal_commands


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


def test_emacs_path_prints_the_client_directory(capsys) -> None:
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["editor", "emacs-path"])

    with pytest.raises(SystemExit) as exited:
        args.func(args)

    client = cli.pathlib.Path(capsys.readouterr().out.strip())
    assert exited.value.code == 0
    assert (client / "pith.el").is_file()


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


_SERVER: ty.Final = "/tmp/tmux-1/default"


def _editors(tmp_path, *workspaces: str) -> None:
    """A live editor server in each tmux session given, its root a repo the file isn't in."""
    for pid, workspace in zip((os.getpid(), os.getppid()), workspaces, strict=False):
        registry.write(
            registry.Record(
                pid=pid,
                socket="/nowhere.sock",
                roots=(str(tmp_path / "repo"),),
                location=location.Location("tmux", _SERVER, workspace, pane=f"%{pid}"),
                started=1.0,
            )
        )


@pytest.fixture(autouse=True)
def _nvim_installed(monkeypatch) -> None:
    """Every program is found, in /opt/bin unless named by its full path; no $EDITOR."""
    monkeypatch.setattr(
        cli.shutil, "which", lambda name: name if name.startswith("/") else f"/opt/bin/{name}"
    )
    monkeypatch.delenv("EDITOR", raising=False)


@pytest.fixture
def shown(monkeypatch) -> list[str]:
    """The tmux session of each editor asked to show a file; the caller runs in session lma."""
    asked: list[str] = []
    monkeypatch.setattr(
        cli.registry,
        "request",
        lambda record, message: asked.append(record.location.workspace) or {"shown": True},
    )
    monkeypatch.setattr(cli.location, "here", lambda: location.Location("tmux", _SERVER, "lma"))
    return asked


def _lemon_wrote_in(monkeypatch, note: pathlib.Path, *, session: str) -> None:
    """An unread reply in *note* from claude:abc, which runs in tmux session *session*."""
    lemons = {"claude:abc": {"front_end": "tmux", "instance": _SERVER, "workspace": session}}
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))
    notice.replied(note, "HillyHad", "c1", "done", lemon="claude:abc")


def _editor_open(*words: str) -> int:
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["editor", "open", *words])
    with pytest.raises(SystemExit) as exited:
        args.func(args)
    return exited.value.code


def test_open_outside_every_root_prefers_the_editor_beside_the_lemon_that_wrote_in_it(
    monkeypatch, shown, tmp_path
) -> None:
    note = tmp_path / "notes" / "guide.md"
    _editors(tmp_path, "work", "lma")
    _lemon_wrote_in(monkeypatch, note, session="work")

    _editor_open(str(note))

    assert shown == ["work"]


def test_open_with_no_editor_near_the_lemon_or_you_starts_one_beside_the_lemon(
    monkeypatch, shown, tmp_path
) -> None:
    note = tmp_path / "notes" / "guide.md"
    _editors(tmp_path, "elsewhere")
    _lemon_wrote_in(monkeypatch, note, session="work")

    exit_code = _editor_open(str(note), "--line", "3", "--focus")

    assert (exit_code, shown) == (0, [])
    assert terminal_commands() == [
        [
            "lemon",
            "open-beside",
            "claude:abc",
            "--focus",
            "--",
            "/opt/bin/nvim",
            "+3",
            str(note.resolve()),
        ]
    ]


def test_a_lemon_opening_a_file_no_one_replied_in_gets_an_editor_beside_itself(
    monkeypatch, shown, tmp_path
) -> None:
    monkeypatch.setenv("FAKE_CHANNEL", "codex:self")
    monkeypatch.setenv("FAKE_LEMONS", json.dumps({"codex:self": {"front_end": "plain"}}))
    note = tmp_path / "notes" / "guide.md"

    _editor_open(str(note))

    assert terminal_commands() == [
        ["lemon", "open-beside", "codex:self", "--", "/opt/bin/nvim", str(note.resolve())]
    ]


def test_an_editor_lemonaid_cant_open_fails_the_command(monkeypatch, capsys, shown, tmp_path):
    monkeypatch.setenv("FAKE_TERMINAL_REFUSES", "1")
    note = tmp_path / "notes" / "guide.md"
    _lemon_wrote_in(monkeypatch, note, session="work")

    exit_code = _editor_open(str(note))

    assert exit_code == 1
    assert "couldn't open an editor beside claude:abc" in capsys.readouterr().err


@pytest.mark.parametrize("focus", [True, False])
def test_focus_asks_lemonaid_to_bring_the_editor_s_pane_forward(
    monkeypatch, shown, tmp_path, focus
) -> None:
    _editors(tmp_path, "work")

    _editor_open(str(tmp_path / "repo" / "guide.md"), *(["--focus"] if focus else []))

    assert terminal_commands() == (
        [["go", "--pane", f"%{os.getpid()}", "--instance", _SERVER]] if focus else []
    )


def test_a_refused_focus_still_shows_the_file(monkeypatch, capsys, shown, tmp_path) -> None:
    monkeypatch.setenv("FAKE_TERMINAL_REFUSES", "1")
    _editors(tmp_path, "work")

    exit_code = _editor_open(str(tmp_path / "repo" / "guide.md"), "--focus")

    assert (exit_code, shown) == (0, ["work"])
    assert "not brought forward" in capsys.readouterr().err


def test_the_editor_whose_workspace_holds_the_file_comes_before_every_other(
    monkeypatch, shown, tmp_path
) -> None:
    guide = tmp_path / "repo" / "guide.md"
    for pid, workspace, root in (
        (os.getpid(), "repo-editor", "repo"),
        (os.getppid(), "lma", "other"),
    ):
        registry.write(
            registry.Record(
                pid=pid,
                socket="/nowhere.sock",
                roots=(str(tmp_path / root),),
                location=location.Location("tmux", _SERVER, workspace, pane="%1"),
                started=1.0,
            )
        )
    _lemon_wrote_in(monkeypatch, guide, session="lma")

    _editor_open(str(guide))

    assert shown == ["repo-editor"]


def test_lemon_names_whose_editor_to_use_over_the_latest_replier(
    monkeypatch, shown, tmp_path
) -> None:
    note = tmp_path / "notes" / "guide.md"
    _editors(tmp_path, "a-session", "b-session")
    lemons = {
        "claude:a": {"front_end": "tmux", "instance": _SERVER, "workspace": "a-session"},
        "claude:b": {"front_end": "tmux", "instance": _SERVER, "workspace": "b-session"},
    }
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))
    notice.replied(note, "HillyHad", "c1", "first", lemon="claude:a")
    notice.replied(note, "HillyHad", "c2", "later", lemon="claude:b")

    _editor_open(str(note), "--lemon", "claude:a")

    assert shown == ["a-session"]


def test_an_editor_that_doesnt_answer_passes_to_the_next_tier(monkeypatch, shown, tmp_path) -> None:
    note = tmp_path / "notes" / "guide.md"
    _editors(tmp_path, "work", "lma")
    _lemon_wrote_in(monkeypatch, note, session="work")

    def request(record, message):
        if record.location.workspace == "work":
            raise registry.Unreachable("the socket is gone")
        shown.append(record.location.workspace)
        return {"shown": True}

    monkeypatch.setattr(cli.registry, "request", request)

    exit_code = _editor_open(str(note))

    assert (exit_code, shown) == (0, ["lma"])


@pytest.mark.parametrize(
    "lemonaid", ["knows no such lemon", "isn't installed"], ids=["where fails", "no lemonaid"]
)
def test_without_the_lemons_location_your_own_editor_shows_it(
    monkeypatch, shown, tmp_path, lemonaid
) -> None:
    note = tmp_path / "notes" / "guide.md"
    _editors(tmp_path, "lma")
    notice.replied(note, "HillyHad", "c1", "done", lemon="claude:abc")
    if lemonaid == "isn't installed":
        monkeypatch.setenv("PITH_LEMONAID", str(tmp_path / "no-such-lemonaid"))

    _editor_open(str(note))

    assert shown == ["lma"]


def test_with_no_nvim_to_start_the_command_fails_so_the_inbox_can_fall_back(
    monkeypatch, capsys, shown, tmp_path
) -> None:
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    monkeypatch.setenv("EDITOR", "no-such-editor")  # not nvim, and yet no warning about that
    note = tmp_path / "notes" / "guide.md"
    _lemon_wrote_in(monkeypatch, note, session="work")

    exit_code = _editor_open(str(note))

    assert (exit_code, terminal_commands()) == (1, [])
    assert capsys.readouterr().err == (
        "pith editor: no-such-editor isn't on PATH, so no editor can open beside claude:abc\n"
    )


def test_an_nvim_found_by_a_relative_path_is_passed_absolute(monkeypatch, shown, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.shutil, "which", lambda name: "bin/nvim")
    note = tmp_path / "notes" / "guide.md"
    _lemon_wrote_in(monkeypatch, note, session="work")

    _editor_open(str(note))

    assert terminal_commands()[0][4] == str(tmp_path / "bin" / "nvim")


def test_the_editor_started_beside_the_lemon_is_editor_and_one_without_a_client_is_warned_of(
    monkeypatch, capsys, shown, tmp_path
) -> None:
    monkeypatch.setenv("EDITOR", "hx --vsplit")
    note = tmp_path / "notes" / "guide.md"
    _lemon_wrote_in(monkeypatch, note, session="work")

    _editor_open(str(note), "--line", "3")

    assert terminal_commands() == [
        [
            "lemon",
            "open-beside",
            "claude:abc",
            "--",
            "/opt/bin/hx",
            "--vsplit",
            "+3",
            str(note.resolve()),
        ]
    ]
    assert "only nvim and emacs have a pith client" in capsys.readouterr().err


@pytest.mark.parametrize(
    "editor",
    ["/usr/local/bin/nvim", "", "/opt/bin/emacsclient", "/opt/bin/emacs"],
    ids=["nvim by path", "unset", "emacsclient", "emacs"],
)
def test_an_editor_with_a_client_or_the_default_opens_without_a_warning(
    monkeypatch, capsys, shown, tmp_path, editor
) -> None:
    monkeypatch.setenv("EDITOR", editor)
    note = tmp_path / "notes" / "guide.md"
    _lemon_wrote_in(monkeypatch, note, session="work")

    _editor_open(str(note))

    assert terminal_commands()[0][4] == (editor or "/opt/bin/nvim")
    assert "pith client" not in capsys.readouterr().err


def _replied_in(code: pathlib.Path) -> None:
    """*code* holds a thread anchored on its line 5, with an unread reply from claude:abc."""
    text = "import os\n\n\ndef f(x):\n    return x + 1\n"
    added = edits.add_comment(
        text,
        "python",
        12,
        len(text),
        author="caleb.gregory",
        body="why?",
        at="2026-12-01T00:00:00Z",
        comment_id="Root",
    )
    text = edits.apply(text, added.edits)
    replied = edits.reply(
        text,
        "python",
        "Root",
        author="HillyHad (Author)",
        body="because",
        at="2026-12-01T00:01:00Z",
        comment_id="Reply",
    )
    code.parent.mkdir(parents=True, exist_ok=True)
    code.write_text(edits.apply(text, replied.edits))
    notice.replied(code, "HillyHad (Author)", "Reply", "because", lemon="claude:abc")


@pytest.mark.parametrize(
    ("line", "expected"), [((), "+5"), (("--line", "2"), "+2")], ids=["the reply's", "--line"]
)
def test_without_a_line_the_editor_opens_at_the_lemons_latest_unread_reply(
    monkeypatch, shown, tmp_path, line, expected
) -> None:
    code = tmp_path / "scratch" / "code.py"
    _replied_in(code)
    lemons = {"claude:abc": {"front_end": "tmux", "instance": _SERVER, "workspace": "work"}}
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))

    _editor_open(str(code), "--lemon", "claude:abc", *line)

    assert terminal_commands()[0][5] == expected


def test_a_named_lemon_s_file_opens_only_beside_that_lemon(monkeypatch, shown, tmp_path) -> None:
    guide = tmp_path / "repo" / "guide.md"
    _editors(tmp_path, "elsewhere", "lma")  # both hold the file; lma is your own
    lemons = {"claude:abc": {"front_end": "tmux", "instance": _SERVER, "workspace": "work"}}
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))

    _editor_open(str(guide), "--lemon", "claude:abc")

    assert shown == []
    assert terminal_commands()[0][:3] == ["lemon", "open-beside", "claude:abc"]


def test_the_editor_that_already_has_the_file_open_comes_before_a_newer_one(
    monkeypatch, tmp_path
) -> None:
    note = tmp_path / "notes" / "guide.md"
    for pid, started in ((os.getpid(), 1.0), (os.getppid(), 2.0)):  # the parent's is newer
        registry.write(
            registry.Record(
                pid=pid,
                socket="/nowhere.sock",
                roots=(),
                location=location.Location("tmux", _SERVER, "work", pane=f"%{pid}"),
                started=started,
            )
        )
    lemons = {"claude:abc": {"front_end": "tmux", "instance": _SERVER, "workspace": "work"}}
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))
    shown_by: list[int] = []

    def request(record, message, timeout=None):
        if message["op"] == "buffer":
            return {"open": record.pid == os.getpid()}
        shown_by.append(record.pid)
        return {"shown": True}

    monkeypatch.setattr(cli.registry, "request", request)
    monkeypatch.setattr(cli.location, "here", lambda: location.Location("tmux", _SERVER, "lma"))

    _editor_open(str(note), "--lemon", "claude:abc")

    assert shown_by == [os.getpid()]


def test_a_stalled_editor_isn_t_asked_once_another_has_the_file_open(monkeypatch, tmp_path) -> None:
    note = tmp_path / "notes" / "guide.md"
    healthy, stalled = os.getppid(), os.getpid()
    for pid, started in ((stalled, 1.0), (healthy, 2.0)):  # the healthy one is newer
        registry.write(
            registry.Record(
                pid=pid,
                socket="/nowhere.sock",
                roots=(),
                location=location.Location("tmux", _SERVER, "work", pane=f"%{pid}"),
                started=started,
            )
        )
    lemons = {"claude:abc": {"front_end": "tmux", "instance": _SERVER, "workspace": "work"}}
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))
    asked: list[tuple[int, str, float | None]] = []

    def request(record, message, timeout=None):
        asked.append((record.pid, message["op"], timeout))
        if record.pid == stalled:
            raise registry.Unreachable("the editor server didn't answer: timed out")
        return {"open": True} if message["op"] == "buffer" else {"shown": True}

    monkeypatch.setattr(cli.registry, "request", request)
    monkeypatch.setattr(cli.location, "here", lambda: location.Location("tmux", _SERVER, "lma"))

    _editor_open(str(note), "--lemon", "claude:abc")

    assert asked == [(healthy, "buffer", cli._PROBE_SECONDS), (healthy, "show", None)]


def test_an_editor_that_didn_t_answer_is_asked_to_show_last(monkeypatch, tmp_path) -> None:
    note = tmp_path / "repo" / "guide.md"
    healthy, stalled = os.getppid(), os.getpid()
    for pid, started, roots in ((stalled, 1.0, (str(tmp_path / "repo"),)), (healthy, 2.0, ())):
        registry.write(
            registry.Record(
                pid=pid,
                socket="/nowhere.sock",
                roots=roots,
                location=location.Location("tmux", _SERVER, "work", pane=f"%{pid}"),
                started=started,
            )
        )
    lemons = {"claude:abc": {"front_end": "tmux", "instance": _SERVER, "workspace": "work"}}
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))
    asked: list[tuple[int, str]] = []

    def request(record, message, timeout=None):
        asked.append((record.pid, message["op"]))
        if record.pid == stalled:
            raise registry.Unreachable("the editor server didn't answer: timed out")
        return {"open": False} if message["op"] == "buffer" else {"shown": True}

    monkeypatch.setattr(cli.registry, "request", request)
    monkeypatch.setattr(cli.location, "here", lambda: location.Location("tmux", _SERVER, "lma"))

    _editor_open(str(note), "--lemon", "claude:abc")

    assert asked == [(stalled, "buffer"), (healthy, "buffer"), (healthy, "show")]


def test_a_dismissed_newer_reply_leaves_the_open_to_the_older_replier_s(
    monkeypatch, tmp_path
) -> None:
    note = tmp_path / "notes" / "guide.md"
    for pid, workspace in ((os.getpid(), "a-session"), (os.getppid(), "b-session")):
        registry.write(
            registry.Record(
                pid=pid,
                socket="/nowhere.sock",
                roots=(),
                location=location.Location("tmux", _SERVER, workspace, pane=f"%{pid}"),
                started=1.0,
            )
        )
    lemons = {
        "claude:a": {"front_end": "tmux", "instance": _SERVER, "workspace": "a-session"},
        "claude:b": {"front_end": "tmux", "instance": _SERVER, "workspace": "b-session"},
    }
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))
    notice.replied(note, "A (Author)", "First", "one", lemon="claude:a")
    notice.replied(note, "B (Author)", "Second", "two", lemon="claude:b")
    row = notice.channel(note, "claude:b")
    subprocess.run([os.environ["PITH_LEMONAID"], "inbox", "read", "--channel", row], check=True)
    shown: list[tuple[str, str | None]] = []

    def request(record, message, timeout=None):
        if message["op"] == "show":
            shown.append((record.location.workspace, message["reply"]))
        return {"open": False} if message["op"] == "buffer" else {"shown": True}

    monkeypatch.setattr(cli.registry, "request", request)
    monkeypatch.setattr(cli.location, "here", lambda: location.Location("tmux", _SERVER, "lma"))

    _editor_open(str(note))

    assert shown == [("a-session", "First")]


def test_with_every_reply_read_an_open_goes_beside_the_caller(monkeypatch, tmp_path) -> None:
    note = tmp_path / "notes" / "guide.md"
    for pid, workspace in ((os.getpid(), "alpha"), (os.getppid(), "beta")):
        registry.write(
            registry.Record(
                pid=pid,
                socket="/nowhere.sock",
                roots=(),
                location=location.Location("tmux", _SERVER, workspace, pane=f"%{pid}"),
                started=1.0,
            )
        )
    lemons = {
        "claude:alpha": {"front_end": "tmux", "instance": _SERVER, "workspace": "alpha"},
        "claude:beta": {"front_end": "tmux", "instance": _SERVER, "workspace": "beta"},
    }
    monkeypatch.setenv("FAKE_LEMONS", json.dumps(lemons))
    monkeypatch.setenv("FAKE_CHANNEL", "claude:beta")  # the calling lemon
    notice.replied(note, "Alpha (Author)", "First", "one", lemon="claude:alpha")
    notice.seen(note, ["First"])  # the person read it
    shown: list[str] = []

    def request(record, message, timeout=None):
        if message["op"] == "show":
            shown.append(record.location.workspace)
        return {"open": False} if message["op"] == "buffer" else {"shown": True}

    monkeypatch.setattr(cli.registry, "request", request)
    monkeypatch.setattr(cli.location, "here", lambda: location.Location("tmux", _SERVER, "lma"))

    _editor_open(str(note))

    assert shown == ["beta"]
