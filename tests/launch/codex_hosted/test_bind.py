import shlex
from pathlib import Path

from lemonaid import launch_token, untracked
from lemonaid.inbox import db
from lemonaid.launch import codex_hosted, codex_launch


def test_the_line_resumes_the_thread_created_with_its_settings(monkeypatch):
    created = []

    def create(address, start, name):
        created.append((address, start, name))
        return "thread-1", start

    monkeypatch.setattr(codex_hosted.daemon, "create_thread", create)
    line = codex_hosted.bind(
        "codex --remote unix:// -m small",
        codex_launch.flags(None, [Path("/roots")]),
        Path("/w"),
        "Ada",
        "t0k",
        True,
    )

    assert shlex.split(line) == [
        "codex",
        "--remote",
        "unix://",
        "-m",
        "small",
        "resume",
        "thread-1",
    ]
    [(address, start, name)] = created
    assert (address, name) == ("unix://", "Ada")
    assert start["model"] == "small"
    assert start["config"]["sandbox_workspace_write.writable_roots"] == ["/roots"]
    assert "projects" not in start["config"]
    assert launch_token.recorded("thread-1") == "t0k"
    with db.connect() as conn:
        assert not untracked.is_marked(conn, "codex:thread-1")


def test_an_untracked_launch_marks_its_thread_before_the_terminal_starts(monkeypatch):
    monkeypatch.setattr(
        codex_hosted.daemon, "create_thread", lambda address, start, name: ("thread-u", start)
    )

    codex_hosted.bind("codex --remote unix://", [], Path("/w"), "", "", False)

    with db.connect() as conn:
        assert untracked.is_marked(conn, "codex:thread-u")


def test_a_wrapped_line_keeps_its_wrapper_and_gives_the_daemon_only_codex_s_flags(monkeypatch):
    starts = []
    monkeypatch.setattr(
        codex_hosted.daemon,
        "create_thread",
        lambda address, start, name: (starts.append(start) or "t2", start),
    )

    line = codex_hosted.bind(
        "env -u P codex --remote=unix:///s.sock -m small", [], Path("/w"), "", "", True
    )

    assert shlex.split(line) == [
        "env",
        "-u",
        "P",
        "codex",
        "--remote=unix:///s.sock",
        "-m",
        "small",
        "resume",
        "t2",
    ]
    assert starts == [{"cwd": "/w", "model": "small"}]


def test_a_sandbox_the_daemon_chose_goes_on_the_line_for_the_terminal_s_turns(monkeypatch):
    monkeypatch.setattr(
        codex_hosted.daemon,
        "create_thread",
        lambda address, start, name: ("t3", {**start, "sandbox": "workspace-write"}),
    )

    line = codex_hosted.bind("codex --remote unix://", [], Path("/w"), "", "", True)

    assert shlex.split(line)[-4:] == ["--sandbox", "workspace-write", "resume", "t3"]


def test_a_custom_socket_gets_no_sandbox_which_codex_would_refuse(monkeypatch):
    monkeypatch.setattr(
        codex_hosted.daemon,
        "create_thread",
        lambda address, start, name: ("t5", {**start, "sandbox": "workspace-write"}),
    )

    line = codex_hosted.bind("codex --remote unix:///s.sock", [], Path("/w"), "", "", True)

    assert shlex.split(line) == ["codex", "--remote", "unix:///s.sock", "resume", "t5"]


def test_a_line_s_own_sandbox_is_not_repeated(monkeypatch):
    monkeypatch.setattr(
        codex_hosted.daemon, "create_thread", lambda address, start, name: ("t4", start)
    )

    line = codex_hosted.bind("codex --remote unix:// -s read-only", [], Path("/w"), "", "", True)

    assert shlex.split(line) == ["codex", "--remote", "unix://", "-s", "read-only", "resume", "t4"]
