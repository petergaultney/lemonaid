"""A Claude lemon with a brief cannot end its turn until its mailbox waiter holds the lock."""

import argparse
import datetime as dt
import json
import os
import threading
import time
import types
from pathlib import Path

import pytest

from lemonaid import brief
from lemonaid.brief import attached, identity
from lemonaid.brief import store as brief_store
from lemonaid.brief.handoff import state as handoff_state
from lemonaid.harness.claude import install_hooks
from lemonaid.hooks import stop_check
from lemonaid.inbox import db
from lemonaid.lineage import links
from lemonaid.messages import cli, store, user_threads, waiter
from lemonaid.rules import end_of_turn, patterns, snapshot
from lemonaid.watch import children_waiter, registry
from tests.rules import shared

_SESSION = "abcd1234-0000-0000-0000-000000000000"


@pytest.fixture(autouse=True)
def _no_inherited_session_identity(monkeypatch):
    for name in ("LEMONAID_CHANNEL", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "TMUX_PANE"):
        monkeypatch.delenv(name, raising=False)


def _briefed(status: str = "working") -> Path:
    path = brief_store.briefs_dir() / "lemon.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# lemon\n\nStatus: {status}\n")
    with db.connect() as conn:
        db.add(conn, "claude:abcd1234", "", metadata={"session_id": _SESSION})
        attached.attach(conn, "claude:abcd1234", path)
        return store.mailbox_for_id(identity.ensure(conn, path))


def _stop(capsys, **extra) -> dict | None:
    stop_check.handle(json.dumps({"session_id": _SESSION, **extra}), grace=0.0)
    out = capsys.readouterr().out
    return json.loads(out) if out else None


def test_a_lemon_without_a_brief_stops_freely(capsys):
    assert _stop(capsys) is None


def test_a_briefed_lemon_without_a_waiter_is_blocked(capsys):
    mailbox = _briefed()

    blocked = _stop(capsys)

    assert blocked is not None
    assert blocked["decision"] == "block"
    assert mailbox.name in blocked["reason"]
    assert "lemonaid watch --self" in blocked["reason"]


def test_an_armed_waiter_lets_the_turn_end(capsys):
    mailbox = _briefed()

    with waiter.armed(mailbox):
        assert _stop(capsys) is None


def test_a_done_lemon_needs_no_waiter(capsys):
    _briefed(status="done")

    assert _stop(capsys) is None


def test_a_second_stop_is_let_through_so_the_lemon_cannot_loop(capsys):
    _briefed()

    assert _stop(capsys, stop_hook_active=True) is None


def test_a_waiter_that_starts_within_the_grace_period_counts():
    mailbox = _briefed()
    release = threading.Event()

    def arm_late() -> None:
        time.sleep(0.2)
        with waiter.armed(mailbox):
            release.wait(5)

    thread = threading.Thread(target=arm_late)
    thread.start()
    try:
        assert waiter.is_armed(mailbox, grace=2.0)
    finally:
        release.set()
        thread.join()


def test_a_second_waiter_for_the_same_lemon_is_refused():
    mailbox = _briefed()

    with (
        waiter.armed(mailbox),
        pytest.raises(waiter.AlreadyArmed, match=mailbox.name),
        waiter.armed(mailbox),
    ):
        pass


def test_mailbox_watch_holds_the_lock_until_it_returns(capsys):
    mailbox = _briefed()
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers())
    args = parser.parse_args(
        ["mailbox", "watch", "--self", "--channel", "claude:abcd1234", "--timeout", "5"]
    )
    thread = threading.Thread(target=args.func, args=(args,))
    thread.start()
    try:
        assert waiter.is_armed(mailbox, grace=2.0)
    finally:
        store.send(mailbox, "Wake up.", "codex:sender")
        thread.join()

    assert "Wake up." in capsys.readouterr().out
    assert not waiter.is_armed(mailbox)


def test_the_stop_hook_installs_beside_existing_ones(tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(
        json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}})
    )

    install_hooks.install("Stop", install_hooks.WAITER_CHECK_COMMAND, settings)
    install_hooks.install("Stop", install_hooks.WAITER_CHECK_COMMAND, settings)

    commands = [
        hook["command"]
        for entry in json.loads(settings.read_text())["hooks"]["Stop"]
        for hook in entry["hooks"]
    ]
    assert commands == ["mine", install_hooks.WAITER_CHECK_COMMAND]

    install_hooks.uninstall("Stop", install_hooks.WAITER_CHECK_COMMAND, settings)
    assert "waiter-check" not in settings.read_text()


def test_a_brief_check_finds_broken_blocks_the_stop_even_with_a_waiter(capsys):
    mailbox = _briefed()
    path = brief_store.briefs_dir() / "lemon.md"
    path.write_text(path.read_text() + "\n## Now\n\n### Done\n\n### Next\n\n- x\n")

    with waiter.armed(mailbox):
        blocked = _stop(capsys)

    assert blocked is not None
    assert "brief check" in blocked["reason"]
    assert "`### Done` in ## Now is empty" in blocked["reason"]
    assert "mailbox watch" not in blocked["reason"]


def test_pending_handoff_suppresses_only_source_waiter_check(capsys):
    _briefed()
    path = brief_store.briefs_dir() / "lemon.md"
    with db.connect() as conn:
        row = handoff_state.request(
            conn,
            path,
            "claude:abcd1234",
            "codex",
            "work",
            "2",
            "@2",
            "%2",
            "claude",
            time.time() + 600,
        )
        assert not handoff_state.pending_source(conn, path, "claude:another", time.time())

    assert _stop(capsys) is None
    path.write_text(path.read_text() + "\n## Now\n\n### Done\n\n### Next\n\n- x\n")
    blocked = _stop(capsys)
    assert "brief check" in blocked["reason"]
    assert "mailbox watch" not in blocked["reason"]

    path.write_text(path.read_text().split("\n## Now")[0] + "\n")
    with db.connect() as conn:
        conn.execute("UPDATE brief_handoffs SET phase = 'failed' WHERE token = ?", (row["token"],))
        conn.commit()
    assert "watch --self" in _stop(capsys)["reason"]


def test_expired_handoff_restores_waiter_check(capsys):
    _briefed()
    path = brief_store.briefs_dir() / "lemon.md"
    with db.connect() as conn:
        handoff_state.request(
            conn,
            path,
            "claude:abcd1234",
            "codex",
            "work",
            "2",
            "@2",
            "%2",
            "claude",
            time.time() - 1,
        )

    assert "watch --self" in _stop(capsys)["reason"]


def _parent_with_child(status: str) -> str:
    _briefed()
    with db.connect() as conn:
        [path] = brief_store.briefs_dir().glob("lemon.md")
        parent_id = identity.read(path.read_text())
        path_child = brief_store.briefs_dir() / "child.md"
        path_child.write_text(f"# child\n\nStatus: {status}\n")
        links.set_parent(conn, identity.ensure(conn, path_child), parent_id)
    return parent_id


def test_a_parent_with_a_child_and_no_children_waiter_is_blocked(capsys):
    mailbox_lemon = _parent_with_child("working")

    with waiter.armed(store.mailbox_for_id(mailbox_lemon)):
        blocked = _stop(capsys)

    assert blocked is not None
    assert "watch --self" in blocked["reason"]


def test_a_parent_whose_children_are_all_done_still_needs_the_waiter(capsys):
    lemon_id = _parent_with_child("done")

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        blocked = _stop(capsys)

    assert blocked is not None
    assert "watch --self" in blocked["reason"]


@pytest.mark.parametrize(
    "command",
    [
        "lemonaid watch briefs --children --self --once",
        "lemonaid watch briefs --children --orphans --self --once",
        "lemonaid watch briefs --children --to blocked --self --once",
    ],
)
def test_any_running_children_waiter_lets_the_parent_stop(capsys, tmp_path, monkeypatch, command):
    lemon_id = _parent_with_child("working")
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path))

    with (
        waiter.armed(store.mailbox_for_id(lemon_id)),
        registry.registered("briefs", [lemon_id], "claude:abcd1234", command),
    ):
        assert "watch --self" in _stop(capsys)["reason"]


def test_a_children_waiter_started_by_another_lemon_for_this_parent_counts(
    capsys, tmp_path, monkeypatch
):
    lemon_id = _parent_with_child("working")
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path))

    with (
        waiter.armed(store.mailbox_for_id(lemon_id)),
        registry.registered("briefs", [lemon_id], "claude:other", "cmd"),
    ):
        assert "watch --self" in _stop(capsys)["reason"]


def test_a_waiter_for_a_different_parent_does_not_let_the_parent_stop(
    capsys, tmp_path, monkeypatch
):
    lemon_id = _parent_with_child("working")
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path))

    with (
        waiter.armed(store.mailbox_for_id(lemon_id)),
        registry.registered("briefs", ["someone-else.AbcDef"], "claude:other", "cmd"),
    ):
        blocked = _stop(capsys)

    assert blocked is not None
    assert "watch --self" in blocked["reason"]


def test_a_done_parent_is_not_asked_to_watch_children(capsys):
    lemon_id = _parent_with_child("working")
    assert _stop(capsys) is not None
    path = brief_store.briefs_dir() / "lemon.md"
    path.write_text(path.read_text().replace("Status: working", "Status: done"))
    assert identity.read(path.read_text()) == lemon_id

    assert _stop(capsys) is None


def test_the_reminder_names_only_the_calling_harnesss_mechanism(monkeypatch):
    claude = children_waiter.reminder()
    monkeypatch.setenv("CODEX_THREAD_ID", "thread")
    codex = children_waiter.reminder()

    assert "--codex-thread" not in claude
    assert "push scout running" in claude
    assert "## Waiters" not in claude + codex
    assert "--codex-thread" not in codex
    assert "escalated" in codex and "escalated" not in claude


def test_a_tell_pattern_holds_the_stop_once_beside_the_waiter_reason(monkeypatch, capsys, tmp_path):
    source = shared.write(tmp_path / "rules", {**shared.MERGE_ASK, "mode": "tell"})
    snapshot.promote(source, patterns.load(source).patterns, dt.datetime.now(dt.UTC))
    shared.configure(Path(os.environ["LEMONAID_CONFIG"]), source)
    monkeypatch.setattr(
        end_of_turn, "print_mode", types.SimpleNamespace(is_print_session=lambda: False)
    )
    _briefed()

    blocked = _stop(capsys, last_assistant_message="Ready to merge?")

    assert blocked is not None
    assert blocked["reason"].startswith("Your final message matches `merge-ask`")
    assert "lemonaid watch --self" in blocked["reason"]
    assert _stop(capsys, last_assistant_message="Ready to merge?", stop_hook_active=True) is None


def test_the_waiter_check_still_runs_when_a_pattern_runs_out_of_time(monkeypatch, capsys, tmp_path):
    slow = {
        **shared.REVIEWER_ASK,
        "mode": "tell",
        "say": "x",
        "regex": r"(a|aa)+$",
        "match": ["aa"],
    }
    source = shared.write(tmp_path / "rules", slow)
    snapshot.promote(source, patterns.load(source).patterns, dt.datetime.now(dt.UTC))
    shared.configure(Path(os.environ["LEMONAID_CONFIG"]), source)
    monkeypatch.setattr(end_of_turn, "SEARCH_SECONDS", 0.05)
    _briefed()
    started = time.monotonic()

    blocked = _stop(capsys, last_assistant_message="a" * 10000 + "!")

    assert time.monotonic() - started < 2
    assert blocked is not None
    assert "No unified watcher is armed" in blocked["reason"]
    assert "matches `reviewer-ask`" not in blocked["reason"]


def test_a_question_without_an_answer_holds_the_turn_even_when_done(capsys):
    _briefed(status="done")
    path = brief_store.briefs_dir() / "lemon.md"
    assert user_threads.start(path, "Why 30 seconds?") == ""

    blocked = _stop(capsys)

    assert blocked is not None
    assert "- T1: Why 30 seconds?" in blocked["reason"]
    assert "lemonaid brief reply --self" in blocked["reason"]

    path.write_text(
        brief.threads.replied(
            path.read_text(), 1, "Its limit resets then.", "lemon", dt.datetime.now()
        )
    )
    assert _stop(capsys) is None


def test_a_settled_thread_and_one_the_lemon_started_hold_nothing(capsys):
    _briefed(status="done")
    path = brief_store.briefs_dir() / "lemon.md"
    user_threads.start(path, "Just so you know.")
    blocked = _stop(capsys)
    assert blocked is not None
    assert "lemonaid brief settle --self" in blocked["reason"]

    now = dt.datetime.now()
    text = brief.threads.settled(path.read_text(), 1, "a note", now)
    path.write_text(text)
    assert _stop(capsys) is None

    asked = brief.verbs_cli.edit(
        path, lambda text: brief.threads.started(text, "Merge?", "lemon", now)[0]
    )
    assert asked == ""
    assert _stop(capsys) is None


def test_a_held_turn_is_told_what_its_user_last_said_in_full(capsys):
    _briefed(status="done")
    path = brief_store.briefs_dir() / "lemon.md"
    user_threads.start(path, "Why?")
    text = path.read_text()
    [asked] = brief.threads.entries(text)
    now = dt.datetime.now()
    text = brief.threads.replied(text, 1, "Its limit.", "lemon", now)
    last = "Some background first. " * 5 + "\n\nWhich option?"
    path.write_text(brief.threads.replied(text, 1, last, asked.turns[0].who, now))

    blocked = _stop(capsys)

    assert blocked is not None
    assert "- T1: Some background first." in blocked["reason"]
    assert "\n\n  Which option?\n" in blocked["reason"]


def test_an_unanswered_thread_holds_one_turn_five_times_and_the_next_again(capsys):
    mailbox = _briefed()
    user_threads.start(brief_store.briefs_dir() / "lemon.md", "Why?")

    with waiter.armed(mailbox):
        held = [_stop(capsys, stop_hook_active=n > 0) is not None for n in range(7)]

        assert held == [True] * 5 + [False] * 2
        assert _stop(capsys) is not None
