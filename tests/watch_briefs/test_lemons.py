import json
import os

import pytest

from lemonaid.brief import archive, lemon_table
from lemonaid.harness.claude import session_socket
from lemonaid.inbox import db
from lemonaid.restore import auto
from lemonaid.watch import briefs_events, briefs_orphans, lemon_liveness, scout_roster

from .shared import lemon, link


@pytest.fixture
def sessions(monkeypatch):
    live = {"s-child", "s-other"}
    monkeypatch.setattr(briefs_orphans, "live_sessions", lambda socket: frozenset(live))
    return live


@pytest.fixture
def grove(sessions, tmp_path):
    parent, _ = lemon("parent", channel="codex:parent", session="s-parent")
    child, child_path = lemon("child", channel="codex:child", session="s-child")
    other, other_path = lemon("other", channel="codex:other", session="s-other")
    link(child, parent)
    sessions.add("s-parent")
    return parent, child, child_path, other, other_path, tmp_path / "state"


def _watch(grove, rows=(), to=frozenset({"merge", "done"}), needs=True):
    return briefs_events.open_watch(grove[5], grove[0], "me", 0, to, rows=tuple(rows), needs=needs)


def _poll(w):
    sent = []
    briefs_events.poll(w, sent.append)
    return sent


def _set_status(path, state):
    path.write_text(path.read_text().replace("Status: working", f"Status: {state}"))


def _mark_exited(channel, stamp):
    with db.connect() as conn:
        conn.execute(
            "UPDATE notifications SET metadata = json_set(metadata, '$.exited_at', ?, "
            "'$.exit_reason', 'logout') WHERE channel = ?",
            (stamp, channel),
        )
        conn.commit()


def test_row_for_a_non_child_reports_its_status_and_needs_changes(grove):
    _, _, _, other, other_path, _ = grove
    w = _watch(grove, [lemon_table.Row(other)])
    _set_status(other_path, "done")
    assert _poll(w) == [f"{other}: Status: none -> done ({other_path})"]
    assert _poll(w) == []


def test_non_child_without_a_row_is_not_watched(grove):
    _, _, _, _, other_path, _ = grove
    w = _watch(grove)
    _set_status(other_path, "done")
    assert _poll(w) == []


def test_row_resolves_a_brief_name(grove):
    _, _, _, other, other_path, _ = grove
    w = _watch(grove, [lemon_table.Row("other")])
    _set_status(other_path, "merge")
    assert _poll(w) == [f"{other}: Status: none -> merge ({other_path})"]


def test_row_customizes_a_childs_wake_statuses(grove):
    _, child, child_path, _, _, _ = grove
    w = _watch(grove, [lemon_table.Row(child, watch=("blocked",))])
    _set_status(child_path, "done")
    assert _poll(w) == []
    child_path.write_text(child_path.read_text().replace("Status: done", "Status: blocked"))
    assert _poll(w) == [f"{child}: Status: done -> blocked ({child_path})"]


def test_row_can_leave_needs_out(grove):
    _, _, _, other, other_path, _ = grove
    w = _watch(grove, [lemon_table.Row(other, watch=("done",))])
    other_path.write_text(other_path.read_text().replace("\n\n", "\n\n- pick one\n\n", 1))
    assert _poll(w) == []


def test_needs_change_wakes_by_default(grove):
    _, _, _, other, other_path, _ = grove
    w = _watch(grove, [lemon_table.Row(other)])
    other_path.write_text(other_path.read_text().rstrip() + "\n- pick a colour\n")
    assert "Needs: pick a colour" in _poll(w)[0]


def test_a_gone_session_is_not_reported_again_after_a_brief_return(grove, sessions):
    _, child, child_path, _, _, _ = grove
    w = _watch(grove)
    sessions.discard("s-child")
    assert _poll(w) == [f"{child}: its tmux session s-child is gone; Status: none ({child_path})"]
    assert _poll(w) == []
    assert _poll(_watch(grove)) == []
    sessions.add("s-child")
    assert _poll(w) == []
    sessions.discard("s-child")
    assert _poll(w) == []


def test_a_lost_lemon_is_not_reported_gone_while_a_restore_runs(grove, sessions):
    _, child, _, _, _, _ = grove
    w = _watch(grove)
    sessions.discard("s-child")
    with db.connect() as conn:
        db.mark_lost(conn, "codex:child", "test", "")
    with auto.lock():
        assert _poll(w) == []
    assert len(_poll(w)) == 1


def test_a_lemon_already_gone_at_first_watch_is_taken_as_seen(grove, sessions):
    sessions.discard("s-child")
    w = _watch(grove)
    assert _poll(w) == []


def test_a_recorded_exit_is_reported_once_per_exit(grove):
    _, child, child_path, _, _, _ = grove
    w = _watch(grove)
    _mark_exited("codex:child", 100.0)
    assert _poll(w) == [f"{child}: its harness exited (logout); Status: none ({child_path})"]
    assert _poll(w) == []
    _mark_exited("codex:child", 200.0)
    assert len(_poll(w)) == 1


def test_a_row_lemon_that_exits_is_reported(grove):
    _, _, _, other, other_path, _ = grove
    w = _watch(grove, [lemon_table.Row(other, watch=("blocked",))])
    _mark_exited("codex:other", 100.0)
    assert _poll(w) == [f"{other}: its harness exited (logout); Status: none ({other_path})"]


def test_a_done_lemon_whose_session_is_gone_is_normal(grove, sessions):
    _, _, child_path, _, _, _ = grove
    _set_status(child_path, "done")
    w = _watch(grove)
    sessions.discard("s-child")
    _mark_exited("codex:child", 100.0)
    assert _poll(w) == []


def test_a_deaf_lemon_is_reported_once_after_it_stays_deaf(grove, monkeypatch):
    _, child, child_path, _, _, _ = grove
    clock, armed = [0.0], [True]
    monkeypatch.setattr(briefs_events.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(lemon_liveness.recipient.waiter, "is_armed", lambda mailbox: armed[0])
    w = _watch(grove)
    armed[0] = False
    assert _poll(w) == []
    clock[0] = 30.0
    assert _poll(w) == []
    clock[0] = 61.0
    (sent,) = _poll(w)
    assert sent.startswith(f"{child}: it is idle with no mailbox waiter")
    assert sent.endswith(f"Status: none ({child_path})")
    clock[0] = 120.0
    assert _poll(w) == []


def test_a_lemon_whose_registered_scout_the_host_serves_is_not_deaf(grove, monkeypatch):
    """As after the laptop sleeps, when every scout's last poll is stale until it next wakes."""
    _, child, _, _, _, _ = grove
    clock = [0.0]
    monkeypatch.setattr(briefs_events.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(lemon_liveness.recipient.waiter, "is_armed", lambda mailbox: False)
    monkeypatch.setattr(lemon_liveness.recipient, "scout_host_up", lambda: True)
    scout_roster.register(child, "codex:child", "child", "")
    w = _watch(grove)
    clock[0] = 61.0
    assert _poll(w) == []

    scout_roster.remove(child)
    assert _poll(w) == []
    clock[0] = 122.0
    assert _poll(w)[0].startswith(f"{child}: it is idle with no mailbox waiter")


def _listed(parked_job: str) -> None:
    sessions = session_socket.claude_dir() / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    (sessions / f"{os.getpid()}.json").write_text(
        json.dumps(
            {
                "pid": os.getpid(),
                "sessionId": "abcd1234-1111-2222-3333-444455556666",
                "messagingSocketPath": "/tmp/cc-socks/unused.sock",
                **({"parkedJobId": parked_job} if parked_job else {}),
            }
        )
    )


def test_a_parked_lemon_is_reported_once_as_deaf_although_its_scout_holds_the_lock(
    grove, monkeypatch
):
    parent = grove[0]
    child, child_path = lemon("parked", channel="claude:abcd1234", session="s-child")
    link(child, parent)
    clock = [0.0]
    monkeypatch.setattr(briefs_events.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(lemon_liveness.recipient.waiter, "is_armed", lambda mailbox: True)
    _listed("")
    w = _watch(grove)
    assert _poll(w) == []

    _listed("1eb3e867")
    assert _poll(w) == []
    clock[0] = 61.0
    (sent,) = _poll(w)
    assert sent.startswith(
        f"{child}: Claude Code moved its conversation to background job 1eb3e867"
    )
    assert sent.endswith(f"Status: none ({child_path})")
    clock[0] = 120.0
    assert _poll(w) == []


def test_a_codex_lemon_whose_messages_codex_holds_is_reported_once_as_deaf(grove, monkeypatch):
    _, child, child_path, _, _, _ = grove
    clock, held = [0.0], [{}]
    monkeypatch.setattr(briefs_events.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(lemon_liveness.recipient.waiter, "is_armed", lambda mailbox: True)
    monkeypatch.setattr(lemon_liveness.recipient, "unrun_codex", lambda: held[0])
    w = _watch(grove)
    assert _poll(w) == []

    held[0] = {"codex:child": "an interrupt (Esc) ended its last turn"}
    assert _poll(w) == []
    clock[0] = 61.0
    assert _poll(w) == [
        f"{child}: an interrupt (Esc) ended its last turn; Status: none ({child_path})"
    ]
    clock[0] = 120.0
    assert _poll(w) == []


def test_a_newly_listed_lemon_already_in_a_wake_status_is_taken_as_seen(grove):
    _, _, _, other, other_path, _ = grove
    w = _watch(grove)
    _set_status(other_path, "done")
    w.rows = (lemon_table.Row(other),)
    assert _poll(w) == []


def test_a_lemon_attached_before_its_first_turn_has_no_row_and_is_not_gone(grove):
    child = grove[1]
    with db.connect() as conn:
        conn.execute("DELETE FROM notifications WHERE channel = 'codex:child'")
        conn.commit()

    with db.connect() as conn:
        assert lemon_liveness.probe(conn, {child: ""})[child] is None


def test_a_lemon_still_without_a_row_after_the_grace_is_gone(grove, monkeypatch):
    child = grove[1]
    with db.connect() as conn:
        conn.execute("DELETE FROM notifications WHERE channel = 'codex:child'")
        conn.commit()

    monkeypatch.setattr(lemon_liveness.time, "time", lambda: 1e12)
    with db.connect() as conn:
        problem = lemon_liveness.probe(conn, {child: ""})[child]

    assert problem and problem.detail == "its inbox session is gone"


def test_an_archived_child_is_dropped_without_a_report(grove, sessions):
    _, _, child_path, _, _, _ = grove
    w = _watch(grove)
    sessions.discard("s-child")
    with db.connect() as conn:
        db.archive_channel(conn, "codex:child", "test", cause="archived", by="test")
        archive.archive(conn, child_path, 0.0, why="test")

    assert _poll(w) == []


def test_a_brief_blip_of_health_does_not_make_a_reported_problem_new(tmp_path):
    gone = lemon_liveness.Problem("gone", "", "its tmux session is gone")
    tracker = lemon_liveness.open_tracker(tmp_path / "live.json", {"c": None})
    assert lemon_liveness.due(tracker, {"c": gone}, 5, 0) == {}
    assert lemon_liveness.due(tracker, {"c": gone}, 5, 6) == {"c": gone}
    lemon_liveness.commit(tracker, {"c": gone})

    assert lemon_liveness.due(tracker, {"c": None}, 5, 10) == {}
    assert lemon_liveness.due(tracker, {"c": gone}, 5, 12) == {}
    assert lemon_liveness.due(tracker, {"c": gone}, 5, 30) == {}

    assert lemon_liveness.due(tracker, {"c": None}, 5, 40) == {}
    assert lemon_liveness.due(tracker, {"c": None}, 5, 46) == {}
    assert lemon_liveness.due(tracker, {"c": gone}, 5, 50) == {}
    assert lemon_liveness.due(tracker, {"c": gone}, 5, 56) == {"c": gone}
