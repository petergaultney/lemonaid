"""Untracked sessions: a hook in one records nothing, and `lemon untrack` removes a tracked one."""

import argparse
import io
import json

import pytest

from lemonaid import groups, untrack_cli, untracked
from lemonaid.config import Config
from lemonaid.harness.claude import bootstrap, notify
from lemonaid.harness.claude import cli as claude_cli
from lemonaid.inbox import db
from lemonaid.launch import plan

_PAYLOAD = json.dumps({"session_id": "abc-123", "cwd": "/work/trial", "hook_event_name": "Stop"})


def _entry(channel: str) -> bootstrap._IndexEntry:
    return bootstrap._IndexEntry(channel.split(":")[1], channel, "name", "msg", {}, 1.0)


def _start_args(**given) -> argparse.Namespace:
    return argparse.Namespace(
        **{
            "harness": "claude",
            "preset": "",
            "shape": "",
            "docs": "",
            "lemon_arg": [],
            "lemon_args": [],
            "brief": "",
            "parent": "",
            "name": "",
            "group": [],
            "prompt": "",
            **given,
        }
    )


def _rows() -> list[str]:
    with db.connect() as conn:
        return [n.channel for n in db.get_active(conn, switch_source=None)]


def test_a_hook_run_in_a_tracked_session_records_it(monkeypatch):
    monkeypatch.delenv(untracked.ENV, raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(_PAYLOAD))

    claude_cli.cmd_notify(argparse.Namespace())

    assert _rows() == ["claude:abc-123"]


@pytest.mark.parametrize("value", ["1", "true", "yes"])
def test_a_hook_run_in_an_untracked_session_records_nothing(monkeypatch, value):
    monkeypatch.setenv(untracked.ENV, value)
    monkeypatch.setattr("sys.stdin", io.StringIO(_PAYLOAD))

    claude_cli.cmd_notify(argparse.Namespace())

    assert _rows() == []


@pytest.mark.parametrize("value", ["", "0", "false"])
def test_a_false_value_means_tracked(monkeypatch, value):
    monkeypatch.setenv(untracked.ENV, value)

    assert not untracked.by_environment()


def test_untrack_removes_a_tracked_session_and_keeps_it_out(monkeypatch, capsys):
    monkeypatch.delenv(untracked.ENV, raising=False)
    notify.handle_notification(_PAYLOAD)
    assert _rows() == ["claude:abc-123"]

    untrack_cli._cmd_untrack(
        argparse.Namespace(lemon="claude:abc-123", use_self=False, channel=None, json=False)
    )
    notify.handle_notification(_PAYLOAD)
    notify.handle_session_start(_PAYLOAD)

    assert _rows() == []


def test_track_lets_an_untracked_channel_be_recorded_again(monkeypatch):
    monkeypatch.delenv(untracked.ENV, raising=False)
    with db.connect() as conn:
        untracked.forget(conn, "claude:abc-123")
    notify.handle_notification(_PAYLOAD)
    assert _rows() == []

    untrack_cli._cmd_track(argparse.Namespace(lemon="claude:abc-123", json=False))
    notify.handle_notification(_PAYLOAD)

    assert _rows() == ["claude:abc-123"]


def test_untrack_drops_the_lemons_group():
    with db.connect() as conn:
        db.add(conn, "claude:abc-123", "hi")
        groups.store.add(conn, groups.store.create(conn, "g"), ["claude:abc-123"])
        untracked.forget(conn, "claude:abc-123")

        assert groups.store.groups_of(conn, "claude:abc-123") == []


def test_lemon_start_untracked_sets_the_variable_in_the_new_shell(tmp_path):
    planned, error = plan.plan(_start_args(untracked=True), Config(), tmp_path)

    assert planned and not error
    assert planned.environment[untracked.ENV] == "1"


def test_a_writer_holds_the_write_lock_once_it_finds_the_channel_tracked():
    with db.connect() as conn:
        assert not db._refused_as_untracked(conn, "claude:abc-123")
        assert conn.in_transaction


def test_a_marked_channel_is_refused_without_leaving_a_transaction_open():
    with db.connect() as conn:
        untracked.mark(conn, "claude:abc-123")

        assert db._refused_as_untracked(conn, "claude:abc-123")
        assert not conn.in_transaction


def test_untrack_drops_the_channel_a_brief_archived_to():
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO archived_channels (lemon_id, channel) VALUES ('Ada.work', 'claude:abc-123')"
        )
        untracked.forget(conn, "claude:abc-123")

        assert conn.execute("SELECT COUNT(*) FROM archived_channels").fetchone()[0] == 0


def test_a_session_start_in_an_untracked_session_marks_its_channel(monkeypatch):
    monkeypatch.setenv(untracked.ENV, "1")
    monkeypatch.setattr("sys.stdin", io.StringIO(_PAYLOAD))

    claude_cli.cmd_session_start(argparse.Namespace())

    with db.connect() as conn:
        assert untracked.is_marked(conn, "claude:abc-123")
    assert _rows() == []


def test_bootstrap_does_not_import_a_marked_channel(monkeypatch):
    scanned = bootstrap._ScanResult([_entry("claude:abc-123"), _entry("claude:other")], 0)
    monkeypatch.setattr(bootstrap, "_scan_session_indices", lambda: scanned)
    with db.connect() as conn:
        untracked.mark(conn, "claude:abc-123")

    result = bootstrap.run_bootstrap(dry_run=True)

    assert [e.channel for e in result.imported] == ["claude:other"]


def test_start_untracked_refuses_a_brief(tmp_path):
    args = _start_args(brief="some-brief", untracked=True)

    planned, error = plan.plan(args, Config(), tmp_path)

    assert planned is None and "--untracked" in error
