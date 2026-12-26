"""A Codex lemon is in the inbox, with its waiting brief, from its SessionStart hook."""

import json
from pathlib import Path

import pytest

from lemonaid.brief import attached
from lemonaid.brief import store as brief_store
from lemonaid.harness.claude import launch_args
from lemonaid.harness.codex import invocation, location, notify, startup
from lemonaid.hooks import session_start
from lemonaid.inbox import db
from lemonaid.launch.restart import process
from lemonaid.watch import codex_scout
from tests import codex_fakes

_THREAD = "01a17da7-96d7-7b41-9cb6-c549f2089108"
_SUBAGENT = "01a17da8-0000-7000-8000-000000000001"
_EXEC = "01a17da8-0000-7000-8000-000000000002"
_CWD = "/work/group-bar-status-dots"
_COMMAND = invocation.command  # conftest stubs it for every test


@pytest.fixture
def codex(tmp_path, monkeypatch, codex_records):
    """Record a thread in the test's Codex; its rollout path for the hook to report."""

    def stored(thread: str, parent: str = "", source: str = "cli") -> Path:
        path = tmp_path / f"rollout-{thread}.jsonl"
        codex_records[thread] = codex_fakes.thread(
            thread, _CWD, parent=parent, path=str(path), source=source
        )
        return path

    monkeypatch.setattr(location.hosting, "under_app_server", lambda: False)
    monkeypatch.setattr(location, "get_tty", lambda: "/dev/ttys055")
    monkeypatch.setattr(location, "get_tmux_session_name", lambda: "group-bar-status-dots")
    monkeypatch.setattr(location, "get_tmux_window_index", lambda: "2")
    monkeypatch.setattr(location, "get_tmux_socket", lambda: "/tmp/tmux-501/default")
    monkeypatch.setattr(location, "get_tmux_session_order", lambda: (100, 50, 7))
    monkeypatch.setenv("TMUX_PANE", "%694")
    for module in (startup, notify):
        monkeypatch.setattr(module, "detect_terminal_switch_source", lambda: "tmux")
        monkeypatch.setattr(module, "get_git_branch", lambda cwd: "group-bar-status-dots")
    monkeypatch.setattr(codex_scout, "ensure_for", lambda thread, lemon_id: False)
    return stored


def _waiting_brief() -> Path:
    path = brief_store.briefs_dir() / "group-bar-status-dots.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# group bar status dots\n\nStatus: working\n")
    with db.connect() as conn:
        attached.attach_pending(
            conn, "group-bar-status-dots", "2", path, attached.live_channels(conn), name="Dots"
        )
    return path


def _start(rollout: Path, thread: str = _THREAD) -> str:
    return session_start.context(
        {
            "session_id": thread,
            "transcript_path": str(rollout),
            "cwd": _CWD,
            "hook_event_name": "SessionStart",
            "source": "startup",
        },
        "codex",
    )


def test_a_starting_codex_lemon_gets_its_row_and_waiting_brief(codex):
    path = _waiting_brief()

    text = _start(codex(_THREAD))

    with db.connect() as conn:
        row = db.get_by_channel(conn, f"codex:{_THREAD}", unread_only=False)
        assert attached.by_channel(conn, [f"codex:{_THREAD}"]) == {f"codex:{_THREAD}": path}
    assert row is not None
    assert row.status == "read"
    assert row.name == "Dots"
    assert row.metadata["tty"] == "/dev/ttys055"
    assert row.metadata["tmux_pane_identity"] == ["%694", 50]
    assert row.metadata["git_branch"] == "group-bar-status-dots"
    assert f"Your brief is {path}" in text


def test_a_starting_codex_lemon_s_thread_is_named_before_its_first_turn(codex, monkeypatch):
    names = codex_fakes.names_set(monkeypatch, {_THREAD: ""})
    path = _waiting_brief()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO lemon_identities (lemon_id, path) VALUES ('FilmyBoy.dots', ?)",
            (str(path),),
        )
        conn.commit()

    _start(codex(_THREAD))

    assert names == [(_THREAD, "Dots (FilmyBoy)")]


def test_the_first_turn_end_updates_the_same_row(codex):
    _waiting_brief()
    rollout = codex(_THREAD)
    _start(rollout)

    notify.handle_notification(
        json.dumps({"type": "agent-turn-complete", "thread-id": _THREAD, "cwd": _CWD})
    )

    with db.connect() as conn:
        rows = conn.execute(
            "SELECT channel, status FROM notifications WHERE channel LIKE 'codex:%'"
        ).fetchall()
        assert attached.by_channel(conn, [f"codex:{_THREAD}"])
    assert [tuple(r) for r in rows] == [(f"codex:{_THREAD}", "unread")]


def test_a_spawned_thread_gets_no_row(codex):
    rollout = codex(_SUBAGENT, parent=_THREAD)

    _start(rollout, _SUBAGENT)

    with db.connect() as conn:
        assert db.get_by_channel(conn, f"codex:{_SUBAGENT}", unread_only=False) is None


def _status(thread: str) -> str | None:
    with db.connect() as conn:
        row = db.get_by_channel(conn, f"codex:{thread}", unread_only=False)
    return row.status if row else None


def _run_hooks_under(monkeypatch, command: list[str]) -> None:
    """Put a process that runs *command* above the hooks; a shell for []."""
    above = process.Identity(
        2, 1, "ttys055", "Mon Dec  7 09:00:00 2026", command[0] if command else "/bin/zsh"
    )
    monkeypatch.setattr(invocation, "command", _COMMAND)
    monkeypatch.setattr(process, "ancestry", lambda pid: [above])
    monkeypatch.setattr(launch_args, "argv", lambda pid: command)


@pytest.mark.parametrize(
    ("command", "interactive"),
    [
        ([], False),  # no `codex` above the hook: the thread's origin decides
        (["codex", "exec", "-o", "/tmp/out", "Review the doc"], False),
        (["codex", "-m", "gpt-6", "e", "resume", _EXEC, "And the tests?"], False),
        (
            ["codex", "-c", "check_for_update_on_startup=false", "--no-daemon", "resume", _EXEC],
            True,
        ),
        (["codex", "app-server", "--listen", "unix://"], True),  # the shared daemon
        (["codex", "--no-daemon", "resume", _EXEC, "exec"], True),  # a prompt, not a subcommand
        (["codex", "-C", "exec", "resume", _EXEC], True),  # a directory named `exec`
        (["codex", "--model=gpt-6", "exec", "Review the doc"], False),
        (["codex", "--image", "a.png", "b.png", "-m", "gpt-6", "exec", "resume", _EXEC], False),
        (["codex", "--image=a.png", "b.png", "-m", "gpt-6", "exec", "resume", _EXEC], False),
        (["codex", "-ia.png", "b.png", "exec", "resume", _EXEC], False),  # `b.png` is a prompt
        (["codex", "--image", "a.png", "exec", "--no-daemon", "resume", _EXEC], True),  # images
        (["codex", "--image", "resume", "-m", "gpt-6", "exec", "resume", _EXEC], False),
        (["codex", "--no-daemon", "Go on", "resume", _EXEC], True),
        (["/usr/local/bin/codex-aarch64-apple-darwin", "--no-daemon", "resume", _EXEC], True),
        (["codex", "--no-daemon", "-i", "a.png", "-", "exec", "-C", ".", "resume", _EXEC], True),
        (["codex", "-i", "a.png", "--", "exec"], True),  # `exec` is a prompt after `--`
    ],
    ids=[
        *("no-codex", "exec", "exec-alias-resume", "terminal-resume", "daemon"),
        *("prompt-exec", "directory-exec", "attached-value-exec", "two-images-exec"),
        *("attached-long-images-exec", "attached-short-images-exec"),
        *("image-named-exec-resume", "image-named-resume-exec"),
        *("prompt-then-resume", "release-binary-resume", "stdin-image-named-exec-resume"),
        "images-end-at-double-dash",
    ],
)
def test_an_exec_thread_gets_a_row_only_when_a_terminal_runs_it(
    codex, monkeypatch, command, interactive
):
    """A lemon's one-shot `codex exec` runs in the lemon's pane, and nobody answers it. Codex
    keeps the source `exec` after `codex resume` opens the thread in a terminal."""
    rollout = codex(_EXEC, source="exec")
    _run_hooks_under(monkeypatch, command)

    _start(rollout, _EXEC)
    started = _status(_EXEC)
    notify.handle_notification(
        json.dumps({"type": "agent-turn-complete", "thread-id": _EXEC, "cwd": _CWD})
    )

    assert (started, _status(_EXEC)) == (("read", "unread") if interactive else (None, None))


def test_a_resumed_thread_keeps_what_its_row_already_knew(codex):
    rollout = codex(_THREAD)
    with db.connect() as conn:
        db.add(conn, f"codex:{_THREAD}", "Waiting", metadata={"model": "gpt-6.1-sol"})
        db.archive_channel(conn, f"codex:{_THREAD}", "test", cause="archived", by="test")

    startup.register({"session_id": _THREAD, "transcript_path": str(rollout), "source": "resume"})

    with db.connect() as conn:
        row = db.get_by_channel(conn, f"codex:{_THREAD}", unread_only=False)
    assert row is not None
    assert row.status == "read"
    assert row.metadata["model"] == "gpt-6.1-sol"
    assert row.metadata["session_start_source"] == "resume"


def test_a_codex_lemon_records_its_launch_token_but_not_the_app_server_s(codex, monkeypatch):
    monkeypatch.setenv("LEMONAID_LAUNCH_TOKEN", "t0k")
    assert location.place("tmux", _THREAD)[1]["launch_token"] == "t0k"

    monkeypatch.setattr(location.hosting, "under_app_server", lambda: True)
    monkeypatch.setattr(location.processes, "running", lambda: [])
    assert location.place("tmux", _THREAD) == ("unknown", {location.DAEMON_KEY: True})


def test_a_hook_under_the_daemon_finds_the_terminal_resuming_its_thread(codex, monkeypatch):
    monkeypatch.setenv("LEMONAID_LAUNCH_TOKEN", "the-daemon-s")
    monkeypatch.setattr(location.hosting, "under_app_server", lambda: True)
    monkeypatch.setattr(
        location.processes,
        "running",
        lambda: [
            location.processes.Running(_THREAD, "", "codex", 10, "then"),  # the daemon
            location.processes.Running(_THREAD, "ttys004", "codex", 11, "then"),
            location.processes.Running("other-thread", "ttys005", "codex", 12, "then"),
        ],
    )
    monkeypatch.setattr(
        location.adapter.tmux.relocation,
        "pane_location",
        lambda socket, tty: {"tty": tty, "tmux_session": "work", "tmux_window": "2"},
    )
    location.launch_token.record(_THREAD, "t0k")

    assert location.place("unknown", _THREAD) == (
        "tmux",
        {
            "tty": "/dev/ttys004",
            "tmux_session": "work",
            "tmux_window": "2",
            "launch_token": "t0k",
            location.DAEMON_KEY: True,
        },
    )
