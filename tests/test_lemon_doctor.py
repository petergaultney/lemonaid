"""`lemon doctor` reports facts about the lemons in scope, listing those that contradict their brief."""

import argparse
import json

import pytest

from lemonaid.brief import attached, identity
from lemonaid.brief import store as brief_store
from lemonaid.harness import mailers
from lemonaid.harness.claude import session_socket
from lemonaid.inbox import db
from lemonaid.lemon_facts import cli
from lemonaid.lineage import links
from lemonaid.messages import recipient, store, waiter
from lemonaid.watch import briefs_orphans, registry


@pytest.fixture(autouse=True)
def _caller(monkeypatch):
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:lead")
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish"])  # nothing runs there
    monkeypatch.setattr(recipient, "_every_tty", lambda: None)  # so each tty asks _tty_commands
    monkeypatch.setattr(briefs_orphans, "live_sessions", lambda socket: frozenset())
    _attach("lead", "claude:lead", "Status: working")


def _attach(name: str, channel: str, status: str, **metadata) -> str:
    path = brief_store.briefs_dir() / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {name}\n\n{status}\n\n## Waiters\n\n- `lemonaid mailbox watch --self`\n")
    with db.connect() as conn:
        db.add(
            conn, channel, "", metadata={"tty": f"/dev/{name}", **metadata}, switch_source="tmux"
        )
        attached.attach(conn, channel, path)
        return identity.ensure(conn, path)


def _child(name: str, channel: str, status: str) -> str:
    with db.connect() as conn:
        lead = identity.ensure(conn, brief_store.briefs_dir() / "lead.md")
    lemon_id = _attach(name, channel, status)
    with db.connect() as conn:
        links.set_parent(conn, lemon_id, lead)
    return lemon_id


def _stop_at_prompt(channel: str) -> None:
    with db.connect() as conn:
        conn.execute(
            "UPDATE notifications SET status = 'unread',"
            " metadata = json_set(metadata, '$.notification_type', 'permission_prompt')"
            " WHERE channel = ?",
            (channel,),
        )
        conn.commit()


def _doctor(*argv: str) -> int:
    parser = argparse.ArgumentParser()
    cli.add_parser(parser.add_subparsers())
    args = parser.parse_args(["doctor", *argv])
    try:
        args.func(args)
    except SystemExit as exit:
        return int(exit.code or 0)

    return 0


def test_children_list_only_the_deaf_or_dead_ones_still_working(capsys):
    dead = _child("worker", "claude:worker", "Status: working")
    _child("finished", "claude:finished", "Status: done")

    assert _doctor("--children", "--self") == 1
    out = capsys.readouterr().out
    assert out.startswith("2 lemons, 1 deaf or dead")
    assert dead in out
    assert "finished" not in out
    assert "dead: its harness is not running" in out
    assert "waiters 0 running, 1 listed" in out


def test_json_gives_every_lemon_in_scope(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["claude"])
    monkeypatch.setattr(waiter, "is_armed", lambda inbox: True)
    _child("worker", "claude:worker", "Status: working")

    assert _doctor("--children", "--self", "--json") == 0
    (row,) = json.loads(capsys.readouterr().out)["lemons"]
    assert row["state"] == "listening"
    assert row["mailbox_waiter"] is True
    assert row["inbox_waiter"] is True  # the name before 0.142, for older readers
    assert row["waiters_listed"] == ["lemonaid mailbox watch --self"]


def test_orphans_are_lemons_with_no_live_parent(capsys):
    orphan = _attach("stray", "claude:stray", "Status: blocked")
    child = _child("worker", "claude:worker", "Status: working")

    assert _doctor("--orphans", "--self", "--json") == 1
    ids = [row["lemon_id"] for row in json.loads(capsys.readouterr().out)["lemons"]]
    assert orphan in ids
    assert child in ids  # its parent, the lead, has no running tmux session here


def test_an_exit_is_reported_with_its_reason(capsys):
    lemon_id = _attach("quit", "claude:quit", "Status: working")
    with db.connect() as conn:
        db.record_exit(conn, "claude:quit", 1.0, "logout", True)

    _doctor(lemon_id)
    assert "(logout)" in capsys.readouterr().out


def test_a_lemon_asking_its_user_is_not_listed(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["claude"])
    _child("asking", "claude:asking", "Status: blocked")
    with db.connect() as conn:
        db.record_turn(conn, "claude:asking", 1.0)
    _stop_at_prompt("claude:asking")

    assert _doctor("--children", "--self") == 0
    assert capsys.readouterr().out == "1 lemons, 0 deaf or dead and not done or archived\n"


def test_a_parked_child_is_listed_with_its_job_although_its_waiter_is_armed(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["claude"])
    monkeypatch.setattr(
        mailers, "held", lambda: {"claude:parked": session_socket.parked_reason("1eb3e867")}
    )
    lemon_id = _child("parked", "claude:parked", "Status: review")

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _doctor("--children", "--self") == 1

    out = capsys.readouterr().out
    assert "parked: Claude Code moved its conversation to background job 1eb3e867" in out


def test_a_codex_child_whose_messages_codex_holds_is_listed_although_its_waiter_is_armed(
    capsys, monkeypatch
):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["codex"])
    held = "Codex has held a queued message for 3 minutes on an idle thread and started no turn"
    monkeypatch.setattr(mailers, "held", lambda: {"codex:held": held})
    lemon_id = _child("held", "codex:held", "Status: review")

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _doctor("--children", "--self") == 1

    assert f"parked: {held}" in capsys.readouterr().out


def test_an_unknown_name_is_skipped_and_the_rest_reported(capsys):
    lemon_id = _attach("worker", "claude:worker", "Status: working")

    _doctor("no-such-lemon", lemon_id, "--json")
    out = json.loads(capsys.readouterr().out)
    assert out["skipped"] == ["no-such-lemon"]
    assert [row["lemon_id"] for row in out["lemons"]] == [lemon_id]


def test_relative_scopes_need_self(capsys):
    assert _doctor("--children") == 2
    assert "add --self" in capsys.readouterr().err


def test_doctor_imports_without_prior_ui_imports():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-c", "import lemonaid.lemon_facts.cli"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr


def test_a_harness_on_a_reused_tty_is_not_this_lemon_running(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["codex"])
    monkeypatch.setattr(cli.owners, "running", lambda: {"another-thread": {"/dev/worker"}})
    _child("worker", "codex:worker", "Status: working")

    assert _doctor("--children", "--self", "--json") == 1
    (row,) = json.loads(capsys.readouterr().out)["lemons"]
    assert (row["harness_running"], row["state"]) == (False, "dead")


def test_all_reads_each_brief_and_the_waiters_a_fixed_number_of_times(capsys, monkeypatch):
    for i in range(20):
        _attach(f"worker{i}", f"claude:worker{i}", "Status: working")
    reads, scans = [], []
    read, running = identity.from_path, registry.running
    monkeypatch.setattr(identity, "from_path", lambda path: reads.append(path) or read(path))
    monkeypatch.setattr(registry, "running", lambda: scans.append(1) or running())

    assert _doctor("--all", "--json") == 1
    assert len(json.loads(capsys.readouterr().out)["lemons"]) == 21
    assert len(reads) <= 2 * 21  # once to scope, once to look each lemon up
    assert len(scans) == 1
