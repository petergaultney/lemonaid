"""`watch stop --self` stops only the caller's own waiters, and a stopped waiter says why."""

import argparse
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from lemonaid.brief import attached, identity, waiters
from lemonaid.brief import store as brief_store
from lemonaid.inbox import db
from lemonaid.lineage import links
from lemonaid.watch import registry, stop_cli, stop_sender, stopping, waiter_lock


def _briefed(channel: str, name: str, listed: str = "") -> Path:
    path = brief_store.briefs_dir() / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {name}\n\nStatus: working\n\n## Waiters\n\n{listed}")
    with db.connect() as conn:
        db.add(conn, channel, "")
        attached.attach(conn, channel, path)
        identity.ensure(conn, path)
    return path


def _start(channel: str, tmp_path: Path, *command: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "lemonaid", *command],
        env={
            **os.environ,
            "LEMONAID_DB": str(tmp_path / "lemonaid.db"),
            "LEMONAID_CHANNEL": channel,
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _registered(channel: str, kind: str) -> bool:
    for _ in range(600):
        if registry.mine(channel, kind):
            return True

        subprocess.run(["sleep", "0.05"])
    return False


def _stop(capsys, channel: str, *selector: str) -> str:
    parser = argparse.ArgumentParser()
    stop_cli.add_parser(parser.add_subparsers())
    args = parser.parse_args(["stop", "--self", "--channel", channel, *selector])
    assert stop_cli.run(args) == 0
    return capsys.readouterr().out


def test_stop_ends_only_the_callers_waiters_and_drops_their_entries(capsys, tmp_path):
    watched = tmp_path / "watched.md"
    watched.write_text("one\n")
    brief = _briefed("claude:mine", "mine", "- `lemonaid mailbox watch --self`\n")
    _briefed("claude:other", "other")
    mine_mailbox = _start("claude:mine", tmp_path, "mailbox", "watch", "--self")
    mine_file = _start("claude:mine", tmp_path, "watch", "file", "--wait", str(watched))
    other_mailbox = _start("claude:other", tmp_path, "mailbox", "watch", "--self")
    try:
        assert _registered("claude:mine", "mailbox")
        assert _registered("claude:mine", "file")
        assert _registered("claude:other", "mailbox")
        assert any("watch file" in c for c in waiters.commands(brief.read_text()))

        assert f"pid {mine_file.pid}" in _stop(capsys, "claude:mine", "file", str(watched))
        _, err = mine_file.communicate(timeout=30)
        assert mine_file.returncode == 143
        assert "stopped by SIGTERM from `lemonaid watch stop`, run by claude:mine" in err
        assert f"lemonaid watch file --wait {watched}" in err
        assert mine_mailbox.poll() is None

        assert f"pid {mine_mailbox.pid}" in _stop(capsys, "claude:mine")
        assert mine_mailbox.wait(timeout=30) == 143
        assert waiters.commands(brief.read_text()) == []

        assert other_mailbox.poll() is None
        assert [w.pid for w in registry.mine("claude:other")] == [other_mailbox.pid]
    finally:
        for process in (mine_mailbox, mine_file, other_mailbox):
            process.kill()
            process.wait()


def test_stop_ends_only_the_callers_usage_watch(capsys, tmp_path):
    _briefed("claude:mine", "mine")
    _briefed("claude:other", "other")
    mine = _start("claude:mine", tmp_path, "usage", "--watch")
    other = _start("claude:other", tmp_path, "usage", "--watch")
    try:
        assert _registered("claude:mine", "usage")
        assert _registered("claude:other", "usage")

        assert f"pid {mine.pid}" in _stop(capsys, "claude:mine", "usage")
        _, err = mine.communicate(timeout=30)
        assert mine.returncode == 143
        assert "stopped by SIGTERM from `lemonaid watch stop`, run by claude:mine" in err
        assert "lemonaid usage --watch" in err

        assert other.poll() is None
        assert [w.pid for w in registry.mine("claude:other", "usage")] == [other.pid]
    finally:
        for process in (mine, other):
            process.kill()
            process.wait()


def test_stop_without_a_waiter_says_so(capsys):
    _briefed("claude:mine", "mine")

    assert "No running waiter" in _stop(capsys, "claude:mine")


def test_an_entry_nobody_holds_is_never_signalled():
    entries = Path(os.environ["LEMONAID_STATE_DIR"]) / "waiters"
    entries.mkdir(parents=True, exist_ok=True)
    gone = entries / "999999.json"
    gone.write_text(
        json.dumps(
            {
                "pid": 999999,
                "channel": "claude:mine",
                "kind": "inbox",
                "targets": ["mine"],
                "command": "lemonaid mailbox watch --self",
                "cwd": "/",
            }
        )
    )
    stop_sender.record(gone, "claude:other")
    alive = entries / f"{os.getpid()}.json"  # this process, holding no lock on it
    alive.write_text(gone.read_text().replace("999999", str(os.getpid())))

    assert registry.mine("claude:mine") == []
    assert not gone.exists()
    assert "outside lemonaid" in stop_sender.describe(gone)
    assert alive.exists()
    alive.unlink()


def test_a_waiter_registers_only_while_it_runs():
    with registry.registered("pr", ("o/r#12",), "claude:mine", "lemonaid watch pr --wait 12") as w:
        assert registry.mine("claude:mine", "pr", "12") == [w]
        assert registry.mine("claude:mine", "pr", "13") == []
        assert waiter_lock.held(
            Path(os.environ["LEMONAID_STATE_DIR"]) / "waiters" / f"{w.pid}.json"
        )

    assert registry.mine("claude:mine") == []


def test_by_lemon_finds_what_mine_finds():
    with registry.registered("pr", ("o/r#12",), "claude:mine", "lemonaid watch pr --wait 12") as w:
        waiters_of = registry.by_lemon()

        assert waiters_of("claude:mine") == registry.mine("claude:mine") == [w]
        assert waiters_of("claude:other") == []
        assert waiters_of("") == []


def test_a_waiter_signalled_outside_lemonaid_says_so(tmp_path):
    _briefed("claude:mine", "mine")
    waiter = _start("claude:mine", tmp_path, "mailbox", "watch", "--self")
    try:
        assert _registered("claude:mine", "mailbox")

        waiter.send_signal(signal.SIGTERM)  # what a stray `pkill -f` does
        _, err = waiter.communicate(timeout=30)
        assert waiter.returncode == 143
        assert "from a process outside lemonaid" in err
    finally:
        waiter.kill()
        waiter.wait()


def test_a_descendant_arming_its_waiters_leaves_its_ancestors_alone(tmp_path):
    lemons = ["claude:parent", "claude:child", "claude:grandchild"]
    with db.connect() as conn:
        ids = [identity.ensure(conn, _briefed(c, c.split(":")[1])) for c in lemons]
        links.set_parent(conn, ids[1], ids[0])
        links.set_parent(conn, ids[2], ids[1])
    ancestors = [_start(c, tmp_path, "mailbox", "watch", "--self") for c in lemons[:2]]
    grandchild = _start(lemons[2], tmp_path, "mailbox", "watch", "--self")
    try:
        assert all(_registered(c, "mailbox") for c in lemons)
        added = _start(
            lemons[2], tmp_path, "brief", "waiter", "add", "--self", "lemonaid mailbox watch --self"
        )
        assert added.wait(timeout=30) == 0

        assert [a.poll() for a in ancestors] == [None, None]
        assert grandchild.poll() is None
    finally:
        for process in (*ancestors, grandchild):
            process.kill()
            process.wait()


_IGNORES_SIGTERM = """
import signal, time
from lemonaid.watch import registry
with registry.registered("file", ("x",), "claude:mine", "lemonaid watch file --wait x"):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    print("ready", flush=True)
    time.sleep(60)
"""


def test_a_stop_that_times_out_leaves_no_note_to_blame_later(tmp_path):
    waiter = subprocess.Popen(
        [sys.executable, "-c", _IGNORES_SIGTERM], stdout=subprocess.PIPE, text=True
    )
    try:
        assert waiter.stdout and waiter.stdout.readline() == "ready\n"
        [found] = registry.mine("claude:mine", "file")

        with pytest.raises(TimeoutError):
            stopping.stop(found, "claude:mine", grace=0.2)

        assert waiter.poll() is None
        assert "outside lemonaid" in stop_sender.describe(registry.entry(waiter.pid))
    finally:
        waiter.kill()
        waiter.wait()


def test_stop_keeps_declared_watches_when_switching_to_unified_waiting(capsys, tmp_path):
    watched = tmp_path / "watched"
    watched.write_text("one")
    brief = _briefed("claude:mine", "mine")
    process = _start("claude:mine", tmp_path, "watch", "file", "--wait", str(watched))
    try:
        assert _registered("claude:mine", "file")
        before = waiters.commands(brief.read_text())
        _stop(capsys, "claude:mine", "--keep-subscriptions")
        assert process.wait(timeout=30) == 143
        assert waiters.commands(brief.read_text()) == before
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
