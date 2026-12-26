"""`tell` says whether its recipient will read the message, and fails when it won't."""

import argparse
import contextlib
import json
import os
import subprocess
import time

import pytest

from lemonaid.brief import attached, identity
from lemonaid.brief import store as brief_store
from lemonaid.harness import mailers, programs
from lemonaid.harness.claude import mail, session_socket
from lemonaid.harness.codex import processes as codex_processes
from lemonaid.harness.codex import queued
from lemonaid.inbox import db
from lemonaid.messages import autoresume, cli, recipient, store, tell_delivery, waiter
from lemonaid.watch import push_scout, scout_failures, scout_roster


@pytest.fixture(autouse=True)
def _sender(monkeypatch):
    for name in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "TMUX_PANE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:sender")
    monkeypatch.setattr(tell_delivery.service, "ensure_running", lambda: None)


def _attach(channel: str, metadata: dict, turn_at: float | None = None) -> str:
    path = brief_store.briefs_dir() / "recipient.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# recipient\n")
    with db.connect() as conn:
        db.add(conn, channel, "", metadata=metadata)
        if turn_at is not None:
            conn.execute(
                "UPDATE notifications SET turn_at = ?, status = 'read' WHERE channel = ?",
                (turn_at, channel),
            )
            conn.commit()
        attached.attach(conn, channel, path)
        return identity.ensure(conn, path)


def _tell(target: str) -> int:
    parser = argparse.ArgumentParser()
    cli.add_tell_parser(parser.add_subparsers())
    args = parser.parse_args(["tell", target, "hello"])
    try:
        args.func(args)
    except SystemExit as exit:
        return int(exit.code or 0)

    return 0


def test_claude_with_an_armed_waiter_is_listening(capsys):
    lemon_id = _attach("claude:listener", {})
    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _tell("claude:listener") == 0

    assert "listening" in capsys.readouterr().err


def test_idle_claude_without_a_waiter_is_deaf_and_tell_fails(capsys):
    _attach("claude:deaf", {})

    assert _tell("claude:deaf") == 1
    assert "is deaf (it is idle" in capsys.readouterr().err


def test_claude_mid_turn_is_fine(capsys):
    _attach("claude:busy", {}, turn_at=time.time())

    assert _tell("claude:busy") == 0
    assert "mid-turn" in capsys.readouterr().err


def test_no_harness_on_the_recorded_tty_is_dead(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish"])
    _attach("codex:gone", {"tty": "/dev/ttys999"})

    assert _tell("codex:gone") == 1
    assert "is dead (its harness" in capsys.readouterr().err


def test_idle_codex_with_a_live_harness_and_no_waiter_is_deaf(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish", "codex"])
    _attach("codex:idle", {"tty": "/dev/ttys998"})

    assert _tell("codex:idle") == 1
    assert "is deaf (it is idle with no mailbox waiter" in capsys.readouterr().err


def test_codex_whose_scout_keeps_failing_is_deaf_with_the_reason(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish", "codex"])
    lemon_id = _attach("codex:live", {"tty": "/dev/ttys998"})
    scout_roster.register(lemon_id, "codex:live", "live", "")
    for _ in range(scout_failures.FAILING_AFTER):
        scout_failures.record(lemon_id, "codex queue exited 1: no codex")

    with waiter.armed(store.mailbox_for_id(lemon_id)):  # between failures, it holds the lock
        assert _tell("codex:live") == 1

    assert "is deaf (its push scout keeps failing: codex queue exited 1: no codex" in (
        capsys.readouterr().err
    )


def test_a_removed_scouts_failures_leave_its_replacement_listening(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish", "codex"])
    lemon_id = _attach("codex:live", {"tty": "/dev/ttys998"})
    scout_roster.register(lemon_id, "codex:live", "live", "")
    for _ in range(scout_failures.FAILING_AFTER):
        scout_failures.record(lemon_id, "codex queue exited 1: no codex")

    scout_roster.remove(lemon_id)

    with waiter.armed(store.mailbox_for_id(lemon_id)):  # a foreground watcher replaces it
        assert _tell("codex:live") == 0
    assert "listening" in capsys.readouterr().err


def test_codex_with_a_live_harness_and_armed_waiter_is_listening(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish", "codex"])
    lemon_id = _attach("codex:live", {"tty": "/dev/ttys998"})

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _tell("codex:live") == 0

    assert "listening" in capsys.readouterr().err


def test_codex_stopped_at_a_question_is_asking_even_with_an_armed_waiter(capsys, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish", "codex"])
    lemon_id = _attach(
        "codex:asking",
        {"tty": "/dev/ttys998", "notification_type": "permission_prompt"},
        turn_at=time.time(),
    )
    with db.connect() as conn:
        conn.execute(
            "UPDATE notifications SET status = 'unread' WHERE channel = ?", ("codex:asking",)
        )
        conn.commit()

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _tell("codex:asking") == 1

    assert "stopped mid-turn to ask its user" in capsys.readouterr().err


def test_message_is_queued_even_when_it_will_not_be_read(capsys):
    lemon_id = _attach("claude:deaf", {})

    _tell("claude:deaf")

    assert store.peek_next(store.mailbox_for_id(lemon_id)) is not None


@pytest.mark.parametrize(
    ("command", "expected"),
    [("claude", True), ("2.1.295", True), ("/opt/bin/codex", True), ("-fish", False), ("1", False)],
)
def test_harness_names(command, expected):
    assert programs.is_harness(command) is expected


def test_dead_harness_outranks_an_armed_waiter():
    row = db.Notification(id=1, channel="claude:x", message="")

    assert (
        recipient.classify(mailers.of("claude:x"), "claude:x", row, False, True, time.time()).state
        == recipient.DEAD
    )


def test_unattached_recipient_has_not_started():
    assert (
        recipient.classify(mailers.of(""), "", None, None, False, time.time()).state
        == recipient.NOT_STARTED
    )


def _ps_fails(monkeypatch, returncode: int, stderr: str) -> None:
    monkeypatch.setattr(
        recipient.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, returncode, "", stderr),
    )


def test_ps_that_errors_on_a_present_tty_is_unknown(monkeypatch, tmp_path):
    _ps_fails(monkeypatch, 1, "ps: illegal argument")
    monkeypatch.setattr(recipient.Path, "exists", lambda path: True)

    assert recipient._tty_commands("/dev/ttys001") is None


def test_ps_that_errors_on_a_missing_tty_means_nothing_runs_there(monkeypatch):
    _ps_fails(monkeypatch, 1, "ps: illegal argument")
    monkeypatch.setattr(recipient.Path, "exists", lambda path: False)

    assert recipient._tty_commands("/dev/ttys001") == []


def test_ps_with_no_match_means_nothing_runs_there(monkeypatch):
    _ps_fails(monkeypatch, 1, "")

    assert recipient._tty_commands("/dev/ttys001") == []


def test_one_ps_answers_for_every_tty_it_lists(monkeypatch):
    monkeypatch.setattr(recipient, "_every_tty", lambda: {"ttys001": ["-fish", "claude"]})
    monkeypatch.setattr(recipient.Path, "exists", lambda path: path.name == "ttys002")
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: None)
    commands = recipient.tty_commands()

    assert commands("/dev/ttys001") == ["-fish", "claude"]
    assert commands("/dev/ttys002") is None  # present but unlisted: ask `ps -t` about it
    assert commands("/dev/ttys003") == []  # gone


def test_the_ps_listing_groups_commands_by_tty(monkeypatch):
    listing = "??       /sbin/launchd\nttys001  -fish\nttys001  /opt/bin/codex app\n"
    monkeypatch.setattr(
        recipient.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, listing, ""),
    )

    assert recipient._every_tty() == {
        "??": ["/sbin/launchd"],
        "ttys001": ["-fish", "/opt/bin/codex app"],
    }


def test_other_harnesses_are_unknown_even_without_a_process():
    row = db.Notification(id=1, channel="opencode:x", message="")

    assert (
        recipient.classify(
            mailers.of("opencode:x"), "opencode:x", row, False, False, time.time()
        ).state
        == recipient.UNKNOWN
    )


def test_claude_stopped_at_a_question_is_asking():
    row = db.Notification(
        id=1,
        channel="claude:x",
        message="",
        status="unread",
        metadata={"notification_type": "permission_prompt"},
        turn_at=time.time() - 6 * 3600,
    )

    assert (
        recipient.classify(mailers.of("claude:x"), "claude:x", row, True, False, time.time()).state
        == recipient.ASKING
    )


def test_a_restored_claude_with_a_turn_left_open_is_not_asking():
    row = db.Notification(
        id=1,
        channel="claude:x",
        message="",
        status="read",
        metadata={"notification_type": "started"},
        turn_at=time.time() - 3600,
    )

    assert (
        recipient.classify(mailers.of("claude:x"), "claude:x", row, True, True, time.time()).state
        == recipient.LISTENING
    )


def test_an_idle_claude_whose_scout_starts_is_listening(capsys, monkeypatch):
    lemon_id = _attach("claude:pushed", {})
    started: list[tuple[str, str]] = []
    scout = contextlib.ExitStack()

    def ensure(session_id: str, recipient_id: str) -> bool:
        started.append((session_id, recipient_id))
        scout.enter_context(waiter.armed(store.mailbox_for_id(recipient_id)))
        return True

    monkeypatch.setattr(push_scout, "ensure", ensure)

    with scout:
        assert _tell("claude:pushed") == 0
    assert started == [("pushed", lemon_id)]
    assert "listening" in capsys.readouterr().err


def _parked(session_id: str, job: str, pid: int = os.getpid()) -> None:
    """*pid*, listed by Claude Code as *session_id*, parked in background job *job* unless it is ""."""
    sessions = session_socket.claude_dir() / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    (sessions / f"{pid}.json").write_text(
        json.dumps(
            {
                "pid": pid,
                "sessionId": session_id,
                "cwd": "/work",
                "messagingSocketPath": "/tmp/cc-socks/unused.sock",
                **({"parkedJobId": job} if job else {}),
            }
        )
    )


def test_a_parked_claude_will_not_read_even_while_its_scout_holds_the_lock(capsys, monkeypatch):
    lemon_id = _attach("claude:abcd1234", {})
    _parked("abcd1234-1111-2222-3333-444455556666", "1eb3e867")

    def no_revive(*args, **kwargs):
        raise AssertionError("tell must not type into a parked pane or start a second copy")

    monkeypatch.setattr(autoresume.revive, "revive", no_revive)
    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _tell("claude:abcd1234") == 1

    err = capsys.readouterr().err
    assert f"queued, but {lemon_id} will not read it" in err
    assert "background job 1eb3e867" in err
    assert 'see docs/recovery.md, under "A parked Claude lemon"' in err
    assert store.pending_count(store.mailbox_for_id(lemon_id)) == 1


def test_parked_outranks_an_armed_waiter_and_a_listing_without_a_job_does_not():
    row = db.Notification(id=1, channel="claude:x", message="")

    parked = recipient.classify(
        mailers.of("claude:x"), "claude:x", row, True, True, time.time(), "Claude Code moved ..."
    )
    listening = recipient.classify(
        mailers.of("claude:x"), "claude:x", row, True, True, time.time(), ""
    )

    assert (parked.state, listening.state) == (recipient.PARKED, recipient.LISTENING)
    assert parked.detail == "Claude Code moved ..."


def test_parked_jobs_are_keyed_by_channel_and_skip_sessions_in_their_pane():
    _parked("abcd1234-1111-2222-3333-444455556666", "1eb3e867")
    _parked("ffff0000-1111-2222-3333-444455556666", "", pid=os.getppid())

    assert mail.parked() == {"claude:abcd1234": session_socket.parked_reason("1eb3e867")}


def _codex_holds(monkeypatch, thread: str, queued_at: float) -> None:
    """Codex took a message for *thread* at *queued_at*."""
    monkeypatch.setattr(queued, "held", lambda home: {thread: queued.Held(1, queued_at)})
    monkeypatch.setattr(codex_processes, "open_threads", lambda max_age=0.0: {thread})
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish", "codex"])


def _turn(channel: str, kind: str, ago: float) -> None:
    """The lemon's hooks last reported a turn that *kind* (started, completed, interrupted)."""
    with db.connect() as conn:
        if kind == "started":  # as the UserPromptSubmit hook records it
            db.record_turn(conn, channel, time.time() - ago)
            db.mark_read(conn, db.get_by_channel(conn, channel, unread_only=False).id)
        else:
            db.record_turn_end(
                conn, channel, "", time.time() - ago, interrupted=kind == "interrupted"
            )


def test_a_codex_lemon_whose_queue_codex_holds_after_an_esc_will_not_read(
    capsys, monkeypatch, tmp_path
):
    _codex_holds(monkeypatch, "held", time.time() - 120)
    lemon_id = _attach("codex:held", {"tty": "/dev/ttys998", "session_id": "held"})
    _turn("codex:held", "interrupted", 300)

    def no_revive(*args, **kwargs):
        raise AssertionError("tell must not type into an interrupted pane or start a second copy")

    monkeypatch.setattr(autoresume.revive, "revive", no_revive)
    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _tell("codex:held") == 1

    err = capsys.readouterr().err
    assert f"queued, but {lemon_id} will not read it: an interrupt (Esc) ended its last turn" in err
    assert 'see docs/recovery.md, under "A Codex lemon whose messages Codex holds"' in err
    assert store.pending_count(store.mailbox_for_id(lemon_id)) == 1


@pytest.mark.parametrize(
    ("queued_ago", "kind", "ago", "said"),
    [
        (10, "completed", 300, "listening"),  # Codex starts it within seconds
        (300, "started", 600, "mid-turn"),  # it waits for the open turn
        (300, "completed", 20, "listening"),  # the turn it waited on just ended
    ],
)
def test_a_codex_lemon_whose_queue_drains_still_listens(
    capsys, monkeypatch, queued_ago, kind, ago, said
):
    _codex_holds(monkeypatch, "drains", time.time() - queued_ago)
    lemon_id = _attach("codex:drains", {"tty": "/dev/ttys998", "session_id": "drains"})
    _turn("codex:drains", kind, ago)

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _tell("codex:drains") == 0

    assert said in capsys.readouterr().err


def test_held_codex_messages_outrank_an_armed_waiter_and_none_do_not():
    row = db.Notification(id=1, channel="codex:x", message="")

    held = recipient.classify(
        mailers.of("codex:x"), "codex:x", row, True, True, time.time(), "Codex has held ..."
    )
    listening = recipient.classify(
        mailers.of("codex:x"), "codex:x", row, True, True, time.time(), ""
    )

    assert (held.state, held.detail) == (recipient.PARKED, "Codex has held ...")
    assert listening.state == recipient.LISTENING


def test_a_claude_whose_scout_host_is_restarting_is_listening(monkeypatch):
    lemon_id = _attach("claude:restarting", {})
    scout_roster.register(lemon_id, "claude:restarting", "", "")
    monkeypatch.setattr(scout_roster, "host_pid", lambda: 0)
    monkeypatch.setattr(scout_roster, "host_coming", lambda: True)
    row = db.Notification(id=1, channel="claude:restarting", message="", status="read")

    state = recipient.classify(
        mailers.of("claude:restarting"),
        "claude:restarting",
        row,
        True,
        recipient.armed(store.mailbox_for_id(lemon_id), scout_roster.host_settling()),
        time.time() + 3600,
    )

    assert state.state == recipient.LISTENING


def test_a_registered_scout_with_no_host_is_not_listening(monkeypatch):
    lemon_id = _attach("claude:orphaned", {})
    scout_roster.register(lemon_id, "claude:orphaned", "", "")
    monkeypatch.setattr(scout_roster, "host_pid", lambda: 0)
    monkeypatch.setattr(scout_roster, "host_coming", lambda: False)

    assert not recipient.armed(store.mailbox_for_id(lemon_id), scout_roster.host_settling())


def test_a_registered_scout_counts_while_its_host_settles_and_not_after(monkeypatch):
    lemon_id = _attach("claude:settled", {})
    scout_roster.register(lemon_id, "claude:settled", "", "")
    monkeypatch.setattr(scout_roster, "host_pid", lambda: 4242)
    monkeypatch.setattr(scout_roster, "host_coming", lambda: False)
    host_lock = scout_roster.host_lock_path()
    host_lock.parent.mkdir(parents=True, exist_ok=True)
    host_lock.write_text("pid 4242\n")  # the host has just taken its lock
    mailbox = store.mailbox_for_id(lemon_id)

    assert recipient.armed(mailbox, scout_roster.host_settling())

    settled = time.time() - 60
    os.utime(host_lock, (settled, settled))
    assert not recipient.armed(mailbox, scout_roster.host_settling())
