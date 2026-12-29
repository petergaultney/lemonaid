"""A scout host asked to restart is replaced if it is in a harness's sandbox, where it stops."""

import argparse
import contextlib
import os
import shutil
import signal
import subprocess
import sys
import textwrap
from collections import abc
from pathlib import Path

import pytest

from lemonaid import process_table
from lemonaid.harness import command_environment
from lemonaid.inbox import watcher_service
from lemonaid.watch import (
    host_successor,
    registry,
    restart,
    restart_cli,
    scout_roster,
    scout_start,
)
from tests.tmux_labels import shared

_refusal = command_environment.refusal  # conftest stubs it for each test

_OLDER_HOST = textwrap.dedent(
    """
    import sys, time
    from lemonaid.watch import registry, restart, scout_roster, waiter_lock

    path = scout_roster.host_lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = waiter_lock.acquire(path)
    host = registry.registered("host", (), "", "lemonaid watch host", version="1", restartable=True)
    with restart.listening(), host:
        while not restart.requested():
            time.sleep(0.05)
    scout_roster.mark_restarting()
    lock.close()
    sys.argv = ["lemonaid", "watch", "host"]
    restart.restart()
    """
)


def _hosts() -> list[registry.Waiter]:
    return [w for w in registry.running() if w.kind == "host"]


@pytest.fixture
def _own_hosts(monkeypatch, tmp_path):
    """Hosts may run, with state of their own and `[watch] reconcile = false`, so nothing else
    starts one."""
    monkeypatch.delenv(scout_start.NO_HOST)
    monkeypatch.setenv(watcher_service.OFF, "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    Path(os.environ["LEMONAID_CONFIG"]).write_text("[watch]\nreconcile = false\n")
    yield
    if pid := scout_roster.host_pid():
        os.kill(pid, signal.SIGKILL)


@contextlib.contextmanager
def _older_host(*sandbox: str) -> abc.Iterator[subprocess.Popen]:
    """One that an older lemonaid started with the environment of Codex's sandbox."""
    with subprocess.Popen(
        [*sandbox, sys.executable, "-c", _OLDER_HOST],
        env={**os.environ, "CODEX_SANDBOX": "seatbelt"},
    ) as process:
        try:
            shared.until(_hosts, 30)
            yield process
        finally:
            process.kill()


@pytest.mark.skipif(
    not shutil.which("sandbox-exec") or process_table.sandboxed(), reason="macOS sandboxes only"
)
@pytest.mark.usefixtures("_own_hosts")
def test_a_host_outside_takes_over_from_one_that_stops_in_its_sandbox():
    with _older_host("sandbox-exec", "-p", "(version 1)(allow default)") as older:
        [asked] = restart.after_upgrade()

        assert asked.pid == older.pid
        assert older.wait(30) == 1
        shared.until(scout_roster.host_pid, 30)
        assert scout_roster.host_pid() != older.pid


@pytest.mark.usefixtures("_own_hosts")
def test_a_host_with_a_sandbox_s_variables_outside_it_restarts_in_place(monkeypatch):
    monkeypatch.setattr(host_successor, "start", lambda pid: pytest.fail("started another"))
    with _older_host() as older:
        restart.after_upgrade()

        shared.until(lambda: any(host.version != "1" for host in _hosts()), 30)
        assert [host.pid for host in _hosts()] == [older.pid]


@pytest.mark.usefixtures("_own_hosts")
def test_a_successor_starts_a_host_once_the_old_one_has_exited():
    with subprocess.Popen([sys.executable, "-c", ""]) as gone:
        host_successor.start(gone.pid)

    shared.until(scout_roster.host_pid, 30)


def _no_log(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(host_successor, "LOG_PATH", tmp_path)


def _no_python(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(host_successor.sys, "executable", str(tmp_path / "none"))


@pytest.mark.usefixtures("_own_hosts")
@pytest.mark.parametrize("break_launch", [_no_log, _no_python])
def test_a_host_whose_successor_cannot_start_stays_up_for_the_next_command_to_ask(
    monkeypatch, tmp_path, break_launch
):
    monkeypatch.setattr(process_table, "in_sandbox", lambda pid: True)
    signaled: list[int] = []
    kill = os.kill
    monkeypatch.setattr(
        restart.os,
        "kill",
        lambda pid, sig: signaled.append(pid) if sig == restart.SIGNAL else kill(pid, sig),
    )
    with _older_host() as older:
        with monkeypatch.context() as broken:
            break_launch(broken, tmp_path)
            assert restart.after_upgrade() == []
        assert signaled == []

        waiting: list[tuple[int, list[int]]] = []
        monkeypatch.setattr(
            host_successor, "start", lambda pid: not waiting.append((pid, [*signaled]))
        )
        assert [host.pid for host in restart.after_upgrade()] == [older.pid]
        assert waiting == [(older.pid, [])]  # it waited before the host was asked
        assert signaled == [older.pid]
        assert restart.after_upgrade() == []


def test_a_host_that_restarts_gets_no_successor(monkeypatch):
    monkeypatch.setattr(scout_start, "ensure_host", lambda: pytest.fail("started another"))

    host_successor.succeed(os.getpid(), wait=0)


_HOST = registry.Waiter(1, "", "host", (), "lemonaid watch host", "/", "", "1", True)


@pytest.fixture
def _signaled(monkeypatch) -> list[int]:
    """The pids signaled, with `_HOST` and one scout of it running."""
    hosted = registry.Waiter(1, "claude:a", "wait", ("a.Bee",), "", "/", hosted=True)
    signaled: list[int] = []
    monkeypatch.setattr(registry, "running", lambda: iter([_HOST, hosted]))
    monkeypatch.setattr(registry, "current", lambda waiter: True)
    monkeypatch.setattr(restart.os, "kill", lambda pid, _: signaled.append(pid))
    return signaled


def _restart_all(capsys) -> str:
    parser = argparse.ArgumentParser()
    restart_cli.add_parser(parser.add_subparsers())
    restart_cli.run(parser.parse_args(["restart", "--all"]))
    return capsys.readouterr().out


def test_restart_says_when_the_host_could_get_no_successor(monkeypatch, capsys, _signaled):
    monkeypatch.setattr(process_table, "in_sandbox", lambda pid: True)
    monkeypatch.setattr(host_successor, "start", lambda pid: False)

    out = _restart_all(capsys)

    assert "nothing could start another in its place" in out and "No running" not in out
    assert _signaled == []


def test_a_command_in_a_sandbox_leaves_the_host_to_one_outside(monkeypatch, capsys, _signaled):
    monkeypatch.setattr(process_table, "in_sandbox", lambda pid: False)
    monkeypatch.setenv("CODEX_SANDBOX", "seatbelt")
    monkeypatch.setattr(command_environment, "refusal", _refusal)

    assert restart.after_upgrade() == []
    out = _restart_all(capsys)
    assert "outside the sandbox" in out and "No running" not in out
    assert _signaled == []

    monkeypatch.delenv("CODEX_SANDBOX")
    assert restart.after_upgrade() == [_HOST]
