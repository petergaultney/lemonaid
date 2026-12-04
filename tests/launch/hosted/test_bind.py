import shlex
from pathlib import Path

from lemonaid import launch_token
from lemonaid.launch import command, hosted


def test_the_line_resumes_the_thread_created_with_its_settings(monkeypatch):
    created = []

    def create(address, start, name):
        created.append((address, start, name))
        return "thread-1"

    monkeypatch.setattr(hosted.daemon, "create_thread", create)
    line = hosted.bind(
        "codex --remote unix:// -m small",
        command.codex_flags(None, [Path("/roots")]),
        Path("/w"),
        "Ada",
        "t0k",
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


def test_a_wrapped_line_keeps_its_wrapper_and_gives_the_daemon_only_codex_s_flags(monkeypatch):
    starts = []
    monkeypatch.setattr(
        hosted.daemon, "create_thread", lambda address, start, name: starts.append(start) or "t2"
    )

    line = hosted.bind("env -u P codex --remote=unix:///s.sock -m small", [], Path("/w"), "", "")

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
