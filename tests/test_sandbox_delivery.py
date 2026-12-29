"""`scripts/sandbox` never delivers to a lemon outside the sandbox.

The script runs from a copy in the test's directory, so its snapshot is of a home made up
here, and the sessions "outside" are this test's own socket and stand-in executables.
"""

import contextlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import typing as ty
from collections import abc
from pathlib import Path

import pytest

from lemonaid import dev_sandbox
from lemonaid.brief import attached
from lemonaid.config import Config
from lemonaid.front_end import interface, openclaw_chat, pick, reach
from lemonaid.harness import launch_args
from lemonaid.harness.codex import outside as codex_outside
from lemonaid.harness.codex import process_records, processes, steering
from lemonaid.harness.openclaw import gateway
from lemonaid.inbox import db
from lemonaid.launch.restart import process
from lemonaid.messages import autoresume_tmux, codex_delivery, codex_steer, revive
from lemonaid.stand import stops
from lemonaid.watch import codex_events, delivery, openclaw_events

_SCRIPT = Path(__file__).parent.parent / "scripts" / "sandbox"
_SESSION = "abcd1234-1111-2222-3333-444455556666"
_THREAD = "01990000-aaaa-7bbb-8ccc-0123456789ab"


class _Outside(ty.NamedTuple):
    """A made-up live install, and what reached the sessions in it."""

    home: Path
    script: types.ModuleType  # `scripts/sandbox` in a checkout there, its snapshot taken
    claude: list[str]  # what was written to the Claude session's socket
    calls: Path  # each command line its stand-in `codex` and `openclaw` were run with


def _listen(path: Path) -> list[str]:
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(4)
    received: list[str] = []

    def serve() -> None:
        while True:
            with server.accept()[0] as conn:
                if written := conn.makefile("rb").read():
                    received.append(json.loads(written)["message"]["content"])

    threading.Thread(target=serve, daemon=True).start()
    return received


def _brief(home: Path, name: str) -> Path:
    path = home / ".lemons" / "brief" / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {name}\n\nBrief-ID: {name}.IndexElf\n\n## Watching\n")
    return path


def _script(checkout: Path) -> types.ModuleType:
    copy = checkout / "scripts" / "sandbox"
    copy.parent.mkdir(parents=True)
    shutil.copyfile(_SCRIPT, copy)
    loader = importlib.machinery.SourceFileLoader("sandbox_script", str(copy))
    script = importlib.util.module_from_spec(
        ty.cast(ty.Any, importlib.util.spec_from_loader(loader.name, loader))
    )
    loader.exec_module(script)
    script._snapshot()
    return script


@pytest.fixture
def outside(monkeypatch) -> abc.Iterator[_Outside]:
    with tempfile.TemporaryDirectory(prefix="lma-out-", dir="/tmp") as directory:  # short: AF_UNIX
        home = Path(directory)
        (home / ".claude" / "sessions").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text('{"crossSessionInbound": "accept"}')
        calls = home / "calls"
        for name in ("codex", "openclaw"):
            stand_in = home / "bin" / name
            stand_in.parent.mkdir(exist_ok=True)
            stand_in.write_text(f'#!/bin/sh\necho "{name} $*" >> {calls}\n')
            stand_in.chmod(0o755)
        (home / ".codex").mkdir()

        live = home / "live.db"
        with db.connect(live) as conn:
            for channel, name, session in (
                ("claude:abcd1234", "claude-lemon", _SESSION),
                (f"codex:{_THREAD}", "codex-lemon", _THREAD),
            ):
                db.add(conn, channel, "", metadata={"session_id": session, "cwd": str(home)})
                attached.attach(conn, channel, _brief(home, name))

        for name in os.environ:
            if name.startswith(("LEMONAID_", "TMUX", "CLAUDE", "CODEX")):
                monkeypatch.delenv(name)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
        monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
        monkeypatch.setenv("PATH", str(home / "bin"), prepend=os.pathsep)
        monkeypatch.setenv("LEMONAID_DB", str(live))
        monkeypatch.setenv("LEMONAID_LOG", str(home / "lemonaid.log"))
        monkeypatch.setenv("LEMONAID_NO_CODEX_APP_SERVER", "1")
        yield _Outside(home, _script(home / "checkout"), _listen(home / "claude.sock"), calls)


def _list_claude(outside: _Outside, pid: int) -> None:
    """List *pid* as Claude Code lists a running session."""
    (outside.home / ".claude" / "sessions" / f"{pid}.json").write_text(
        json.dumps(
            {
                "pid": pid,
                "sessionId": _SESSION,
                "cwd": str(outside.home),
                "messagingSocketPath": str(outside.home / "claude.sock"),
            }
        )
    )


@contextlib.contextmanager
def _running(script: types.ModuleType, *command: str) -> abc.Iterator[subprocess.Popen[str]]:
    """`lemonaid *command*` in the sandbox, ended with everything it started."""
    process = subprocess.Popen(
        [sys.executable, "-m", "lemonaid", *command],
        env=script._environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    try:
        yield process
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def _settled(reached: abc.Callable[[], object], seconds: float) -> None:
    """Wait for something to be delivered, or for *seconds* without it."""
    deadline = time.monotonic() + seconds
    while not reached() and time.monotonic() < deadline:
        time.sleep(0.05)


def _run(script: types.ModuleType, *command: str, **extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "lemonaid", *command],
        env={**script._environment(), **extra},
        capture_output=True,
        text=True,
        timeout=40,
    )


def _told(script: types.ModuleType, own: dict[str, str]) -> str:
    """What `watch --self --push` said, once the session that *own* names took a sandbox brief,
    asked for a push scout and was sent a message."""
    assert _run(script, "brief", "new", "--self", "try it", **own).returncode == 0
    pushed = _run(script, "watch", "--self", "--push", **own)
    lemon_id = _run(script, "brief", "id", "--self", **own).stdout.strip()
    _run(script, "tell", lemon_id, "hello from the sandbox")
    return pushed.stdout


def test_a_live_claude_session_that_took_a_sandbox_brief_gets_nothing(outside):
    _list_claude(outside, os.getpid())

    with _running(outside.script, "watch", "host"):
        pushed = _told(outside.script, {"CLAUDE_CODE_SESSION_ID": _SESSION})
        _settled(lambda: outside.claude, 2)

    assert outside.claude == []
    assert "outside the sandbox" in pushed


def test_a_live_codex_thread_that_took_a_sandbox_brief_gets_nothing(outside):
    with (
        _running(outside.script, "watch", "host"),
        _running(outside.script, "mailbox", "deliver", "--interval", "0.1"),
    ):
        _told(outside.script, {"CODEX_THREAD_ID": _THREAD})
        _settled(outside.calls.exists, 5)

    assert not outside.calls.exists()
    assert "outside the sandbox" in (outside.home / "lemonaid.log").read_text()


@contextlib.contextmanager
def _process(environment: abc.Mapping[str, str], *arguments: str) -> abc.Iterator[int]:
    """The pid of a process started with *environment* and *arguments*, once it runs: just
    after the start, Linux shows its environment as empty."""
    with subprocess.Popen(
        [sys.executable, "-c", "import time; print(flush=True); time.sleep(120)", *arguments],
        env=environment,
        stdout=subprocess.PIPE,
    ) as started:
        try:
            assert started.stdout and started.stdout.readline()
            yield started.pid
        finally:
            started.kill()


def test_a_claude_session_started_in_the_sandbox_still_gets_its_mail(outside):
    with _process(outside.script._environment()) as pid:
        _list_claude(outside, pid)
        with _running(outside.script, "watch", "host"):
            pushed = _told(outside.script, {"CLAUDE_CODE_SESSION_ID": _SESSION})
            _settled(lambda: len(outside.claude) > 1, 20)

    assert "push scout running" in pushed
    assert "hello from the sandbox" in outside.claude[-1]


@pytest.fixture
def sandbox(monkeypatch, tmp_path) -> Path:
    monkeypatch.setenv(dev_sandbox.ROOT, str(tmp_path / "sandbox"))
    return tmp_path / "sandbox"


@pytest.mark.parametrize(
    "environment, arguments, inside",
    [
        ({"LEMONAID_SANDBOX": "/a b/sandbox"}, (), True),
        ({"LEMONAID_SANDBOX": "/a"}, (), False),
        ({"LEMONAID_SANDBOX": "/a b/sandbox c"}, (), False),
        ({"NOTE": "x\nLEMONAID_SANDBOX=/a b/sandbox"}, (), False),
        ({}, ("", "LEMONAID_SANDBOX=/a b/sandbox"), False),
    ],
)
def test_only_the_variable_itself_puts_a_process_in_the_sandbox(
    environment, arguments, inside, monkeypatch
):
    monkeypatch.setenv(dev_sandbox.ROOT, "/a b/sandbox")
    with _process({"PATH": os.environ["PATH"], **environment}, *arguments) as pid:
        assert (dev_sandbox.refusal((pid,)) == "") == inside
        assert dev_sandbox.refusal((pid, os.getpid())) != ""


_OLD, _NEW = "thread-before-clear", "thread-after-clear"


@pytest.mark.parametrize(
    "terminal, daemon_runs, allowed",
    [
        (["codex", "--no-daemon", "resume", _OLD], [], {_NEW}),
        (["codex", "--no-daemon", "resume", _OLD], [_NEW], set()),
        (["codex", "-i", "a.png", "--no-daemon", "resume", _OLD], [], {_NEW}),
        (["codex", "resume", _OLD], [], set()),
        (["codex", "resume", _OLD, "--", "--no-daemon"], [], set()),
        (["codex", "-m", "--no-daemon", "resume", _OLD], [], set()),
        (["codex", "--remote", "unix://", "resume", _OLD], [_OLD, _NEW], set()),
    ],
    ids=[
        "own-server",
        "also-on-the-daemon",
        "own-server-after-an-image",
        "may-join-the-daemon",
        "flag-in-the-prompt",
        "flag-as-a-value",
        "on-the-daemon",
    ],
)
def test_a_codex_terminal_in_the_sandbox_gets_mail_only_for_the_thread_it_runs_itself(
    terminal, daemon_runs, allowed, sandbox, monkeypatch
):
    """The terminal resumed one thread, then `/clear` gave it another."""
    argv = {11: terminal, 12: ["codex", "app-server"]}
    live = {pid: processes._Live("1", "ttys001", words) for pid, words in argv.items()}
    reported = [(11, _OLD), (11, _NEW), *((12, thread) for thread in daemon_runs)]
    records = [
        process_records.Record(when, thread, process.Identity(pid, 1, "ttys001", "1", "codex"))
        for when, (pid, thread) in enumerate(reported)
    ]
    monkeypatch.setattr(processes, "_live", lambda: live)
    monkeypatch.setattr(process_records, "since", lambda when: records)
    monkeypatch.setattr(launch_args, "argv", argv.get)
    monkeypatch.setattr(launch_args, "environment", lambda pid: {dev_sandbox.ROOT: str(sandbox)})

    assert {each for each in (_OLD, _NEW, "unknown") if not codex_outside.refusal(each)} == allowed


def test_mail_for_a_codex_thread_outside_is_neither_steered_nor_queued(sandbox, monkeypatch):
    asked: list[str] = []
    monkeypatch.setattr(processes, "running", lambda max_age=0.0: [])
    monkeypatch.setattr(steering, "address", lambda thread: asked.append(thread) or "")

    with pytest.raises(RuntimeError, match="outside the sandbox"):
        codex_steer.steer(_THREAD, "hello", lambda text: codex_delivery._queue(_THREAD, text))
    with pytest.raises(delivery.Failed, match="outside the sandbox"):
        codex_events.to_thread(_THREAD, "watch-pr", "Look.")("merged")
    assert asked == []


def test_no_openclaw_turn_starts_from_the_sandbox(sandbox):
    deliver = openclaw_events.turn("agent:main", "/nonexistent/openclaw", 1, str)

    with pytest.raises(delivery.Failed, match="outside the sandbox"):
        deliver("hello")


def test_a_stand_in_the_sandbox_stops_no_openclaw_turn(sandbox, monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(gateway, "call", lambda cli, method, *_: called.append(method) or {})
    with db.connect() as conn:
        db.add(conn, "openclaw:agent:main:main", "", switch_source=openclaw_chat.NAME)

    assert "outside the sandbox" in stops.stop("openclaw:agent:main:main")
    assert called == []


def _row(**metadata: object) -> db.Notification:
    return db.Notification(
        id=1, channel="claude:abcd1234", message="", metadata=metadata, switch_source="tmux"
    )


def test_a_lemon_in_a_live_terminal_is_neither_typed_into_nor_resumed(sandbox, monkeypatch):
    typed: list[str] = []

    def type_into(row: db.Notification, *_: object) -> str:
        typed.append(row.metadata["tmux_socket"])
        return ""

    monkeypatch.setattr(
        pick, "named", lambda name: interface.FrontEnd(None, None, type_into, type_into)
    )
    live = _row(tmux_socket="/tmp/tmux-501/default")
    inside = _row(tmux_socket=str(sandbox / "tmux.sock"))

    for start in (True, False):
        assert "outside the sandbox" in revive.bring_back(live, start, Config(), "wake up")
        assert revive.bring_back(inside, start, Config(), "wake up") == ""
    assert "outside the sandbox" in autoresume_tmux.typable(live)[1]
    assert "outside the sandbox" in reach.why_not(live, None)
    assert reach.why_not(inside, None) == ""
    assert typed == [str(sandbox / "tmux.sock")] * 2


def test_no_process_is_read_and_nothing_is_outside_when_no_sandbox_is_set():
    assert dev_sandbox.refusal(pytest.fail("read") for _ in range(1)) == ""
    assert dev_sandbox.terminal_refusal("") == ""
