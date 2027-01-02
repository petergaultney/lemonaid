"""A command in `scripts/sandbox` ends no lemon, releases no place, writes in no PO box folder
and starts no OpenClaw session outside the sandbox.

The made-up home is `test_sandbox_delivery.py`'s, with a config and a tmux server of its own.
"""

import os
import shutil
import subprocess
import typing as ty
import uuid
from collections import abc
from pathlib import Path

import pytest

from lemonaid.config import PlaceRoot
from lemonaid.harness.codex import daemon
from lemonaid.inbox import db
from lemonaid.launch.restart import pane, process
from lemonaid.places import lifecycle

from .test_sandbox_delivery import _THREAD, _Outside, _run, _settled, outside, sandbox

__all__ = ["outside", "sandbox"]  # fixtures

_GARDEN = "openclaw:agent:garden:main"
_OPENCLAW = """#!/bin/sh
echo "$*" >> {calls}
case "$1 $2" in
  "agents list") echo '[{{"id": "garden", "workspace": "{home}", "isDefault": true}}]' ;;
  *) echo '{{"ok": true, "sessionId": "sid-new"}}' ;;
esac
"""
_CONFIG = """
[backends.codex]
resume_command = "codex --no-daemon resume {{session_id}}"

[[places.roots]]
path = "{root}"
list = "ls -d {root}/*"
path_of = "echo {root}/{{key}}"
create = "mkdir {root}/{{key}}"
destroy = "rmdir {root}/{{key}}"

[po-box]
root = "{shared}"
owner = "grant"
"""


@pytest.fixture
def home(outside: _Outside) -> Path:
    """`outside`'s home, whose config names a place root, `repo`, and a PO box folder, `shared`."""
    for folder in ("repo/mine", "shared", ".config/lemonaid"):
        (outside.home / folder).mkdir(parents=True)
    (outside.home / ".config" / "lemonaid" / "config.toml").write_text(
        _CONFIG.format(root=(outside.home / "repo").resolve(), shared=outside.home / "shared")
    )
    (outside.home / "bin" / "openclaw").write_text(
        _OPENCLAW.format(home=outside.home, calls=outside.calls)
    )
    outside.calls.touch()
    outside.script._snapshot()
    return outside.home


def _session(
    socket: Path, name: str, directory: Path, command: str, environment: abc.Mapping[str, str]
) -> None:
    """Start tmux session *name* on *socket*, running *command* in *directory*."""
    line = f"tmux -S {socket} -f /dev/null new-session -d -s {name} -c {directory}"
    subprocess.run([*line.split(), command], env=environment, check=True)


class _Codex(ty.NamedTuple):
    channel: str
    process: process.Identity


def _started(
    home: Path, socket: Path, environment: abc.Mapping[str, str], thread: str
) -> tuple[process.Identity, dict[str, str]]:
    """A Codex on *thread* in a new tmux server on *socket*, and where its hooks say it is."""
    line = f"exec {home / 'bin' / 'codex'} --no-daemon resume {thread}"
    _session(socket, "work", home, line, environment)
    pid = int(pane.run(str(socket), "display-message", "-p", "-t", "work", "#{pane_pid}"))

    def running() -> process.Identity | None:
        found = process.inspect(pid)  # the shell, until it has become the Codex
        return found if found and Path(found.executable).name == "codex" else None

    _settled(running, 5)
    started = running()
    assert started
    return started, {
        "session_id": thread,
        "cwd": str(home),
        "tty": f"/dev/{started.tty}",
        "tmux_socket": str(socket),
        "tmux_session": "work",
    }


@pytest.fixture
def codex(home: Path, outside: _Outside, request) -> abc.Iterator[_Codex]:
    """A Codex lemon with a sandbox brief that says `done`, in a tmux server outside the
    sandbox, or with the param "inside", in the sandbox's own."""
    if not shutil.which("tmux") or not shutil.which("cc"):
        pytest.skip("tmux and a C compiler are needed")

    source = home / "codex.c"
    source.write_text("#include <unistd.h>\nint main(void) { for (;;) pause(); }\n")
    subprocess.run(["cc", str(source), "-o", str(home / "bin" / "codex")], check=True)
    thread = str(uuid.uuid4())  # lemonaid finds it among every process on the machine
    lemon = f"codex:{thread}"
    inside = getattr(request, "param", "") == "inside"
    socket = outside.script.SOCKET if inside else home / "tmux.sock"
    try:
        running, where = _started(
            home, socket, outside.script._environment() if inside else os.environ, thread
        )
        with db.connect(outside.script.DB) as conn:
            db.add(conn, lemon, "", switch_source="tmux", metadata=where)
        own = {"CODEX_THREAD_ID": thread}
        for command in (("new", "--self", "try it"), ("status", "--self", "done")):
            assert _run(outside.script, "brief", *command, **own).returncode == 0
        yield _Codex(lemon, running)
    finally:
        subprocess.run(["tmux", "-S", str(socket), "kill-server"], capture_output=True)


@pytest.mark.parametrize("command", ["end", "restart", "move"])
def test_a_live_lemon_that_took_a_sandbox_brief_keeps_running(command, codex, home, outside):
    destination = [str(home / "repo" / "mine")] if command == "move" else []

    said = _run(outside.script, "lemon", command, codex.channel, *destination)

    assert said.returncode == 1
    assert "outside the sandbox" in said.stderr
    assert process.same(codex.process)


@pytest.mark.parametrize("codex", ["inside"], indirect=True)
def test_a_lemon_started_in_the_sandbox_still_ends(codex, outside):
    said = _run(outside.script, "lemon", "end", codex.channel)

    assert said.returncode == 0, said.stderr
    assert not process.same(codex.process)


def test_no_thread_on_the_shared_codex_daemon_is_interrupted(sandbox, monkeypatch, tmp_path):
    (tmp_path / "daemon.sock").touch()
    monkeypatch.setattr(daemon, "connected", lambda *_, **__: pytest.fail("joined the daemon"))

    with pytest.raises(daemon.Unreachable, match="outside the sandbox"):
        daemon.interrupt(f"{daemon.SCHEME}{tmp_path / 'daemon.sock'}", _THREAD)


def test_a_live_openclaw_session_that_took_a_sandbox_brief_is_not_archived(home, outside):
    with db.connect(outside.script.DB) as conn:
        db.add(conn, _GARDEN, "", switch_source="openclaw-chat")
    own = {"LEMONAID_CHANNEL": _GARDEN}
    for command in (("new", "--self", "try it"), ("status", "--self", "done")):
        assert _run(outside.script, "brief", *command, **own).returncode == 0

    said = _run(outside.script, "lemon", "end", _GARDEN)

    assert "sessions archive" not in outside.calls.read_text()
    assert said.returncode == 1
    assert "outside the sandbox" in said.stderr


def test_no_openclaw_session_is_created(home, outside):
    codex_home = home / ".openclaw" / "agents" / "garden" / "agent" / "codex-home"

    said = _run(
        outside.script,
        *("lemon", "start", "--prompt", "hello"),
        CODEX_HOME=str(codex_home),
        CODEX_THREAD_ID=_THREAD,
    )

    assert "sessions.create" not in outside.calls.read_text()
    assert said.returncode == 1
    assert "outside the sandbox" in said.stderr


@pytest.fixture(params=["root outside", "root in the sandbox"])
def root(request, home, outside) -> Path:
    """The place root in the sandbox's config: `repo`, or a directory in the sandbox whose hooks
    still name the places in `repo`."""
    repo = (home / "repo").resolve()
    if request.param == "root outside":
        return repo

    inner = (outside.script.SANDBOX / "repo").resolve()
    inner.mkdir()
    config = outside.script.CONFIG
    config.write_text(config.read_text().replace(f'path = "{repo}"', f'path = "{inner}"'))
    return inner


@pytest.mark.usefixtures("root")
def test_a_place_outside_is_not_released(home, outside):
    try:
        said = _run(outside.script, "place", "toss", "mine", "--yes", "--force")
    finally:
        outside.script._end_server()

    assert (home / "repo" / "mine").exists()
    assert said.returncode == 1
    assert "outside the sandbox" in said.stderr


@pytest.mark.usefixtures("root")
def test_a_sandbox_session_working_in_a_place_outside_closes_without_releasing_it(home, outside):
    socket = outside.script.SOCKET
    for name, directory in (("mine", home / "repo" / "mine"), ("other", home)):
        _session(socket, name, directory, "cat", outside.script._environment())

    def sessions() -> list[str]:
        return pane.run(str(socket), "list-sessions", "-F", "#{session_name}").split()

    try:
        said = _run(outside.script, "place", "toss", "mine", "--yes", "--force")
        _settled(lambda: sessions() == ["other"], 5)  # the reaper's own session ends last
        assert sessions() == ["other"]
    finally:
        outside.script._end_server()

    assert (home / "repo" / "mine").exists()
    assert said.returncode == 0
    assert "outside the sandbox" in said.stderr


def test_a_place_outside_is_not_acquired(root, home, outside):
    said = _run(outside.script, "place", "acquire", "new", "--root", str(root))

    assert not (home / "repo" / "new").exists()
    assert said.returncode == 1
    assert "outside the sandbox" in said.stderr


def test_a_place_under_a_root_in_the_sandbox_is_acquired(sandbox):
    root = sandbox / "repo"
    root.mkdir(parents=True)
    places = PlaceRoot(path=root, path_of=f"echo {root}/{{key}}", create="mkdir {key}")

    assert lifecycle.acquire_key("new", places) == ((root / "new").resolve(), None)


def test_no_place_is_acquired_when_its_hooks_cannot_say_where_it_would_be(sandbox, tmp_path):
    root = sandbox / "repo"
    root.mkdir(parents=True)
    made = tmp_path / "outside"
    places = PlaceRoot(
        path=root, path_of=f"ls -d {made}/{{key}}", create=f"mkdir -p {made}/{{key}}"
    )

    directory, error = lifecycle.acquire_key("new", places)

    assert (directory, made.exists()) == (None, False)
    assert error and "path_of" in error


def test_nothing_is_written_in_a_po_box_folder_outside(home, outside):
    own = {"CODEX_THREAD_ID": _THREAD}
    assert _run(outside.script, "brief", "new", "--self", "try it", **own).returncode == 0

    _run(outside.script, "brief", "po-box", "--self", **own)
    said = _run(outside.script, "tell", "cedar/PondElf", "hello", **own)

    assert list((home / "shared").rglob("*")) == []
    assert said.returncode == 1
    assert "outside the sandbox" in said.stderr
