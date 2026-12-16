"""Every recent OpenClaw conversation as a lemon: which sessions, how they're named, and when
the rows this adds are archived."""

import sqlite3
import time

from lemonaid.brief import attached
from lemonaid.brief import store as brief_store
from lemonaid.config import load_config
from lemonaid.front_end import openclaw_chat
from lemonaid.harness import openclaw
from lemonaid.harness.openclaw import lemons, sessions, sync
from lemonaid.inbox import db
from lemonaid.messages import tell_delivery
from lemonaid.stand import lemon as stand_lemon

NOW = 1_800_000_000_000
DAY = 86_400_000
AGENT = sync.Agent("main", "Ada", "/srv/agent-home", True)
BARN = sync.Agent("garden", "garden", "/srv/garden", False)
AGENTS = {"main": AGENT, "garden": BARN}
ROOM = "agent:main:matrix:channel:!r00mA1b2:grove.example"
SIGNAL = "agent:main:signal:direct:uuid:abc"
BARN_ROOM = "agent:garden:matrix:channel:!g4rd3n:grove.example"
BARN_MAIN = "agent:garden:main"
CRON = "agent:main:cron:3fa3"
THREAD = f"{ROOM}:thread:a5a3"


def _session(key: str, age_days: float = 1) -> sessions.Session:
    at = int(NOW - age_days * DAY)
    return sessions.Session(key, "id", key.split(":")[1], "group", "done", at, 0, 0, at)


def _heartbeat(found: sessions.Session, at: int) -> sessions.Session:
    return found._replace(updated_ms=at)


def _rows() -> dict[str, db.Notification]:
    with db.connect() as conn:
        return {
            channel: db.get_by_channel(conn, channel, unread_only=False)
            for (channel,) in conn.execute("SELECT channel FROM notifications").fetchall()
        }


def test_conversations_are_recent_chats_and_leave_out_cron_runs_and_threads():
    found = {key: _session(key) for key in (ROOM, SIGNAL, CRON, THREAD)} | {
        "old": _session(SIGNAL, 30)._replace(key="agent:main:signal:direct:old")
    }

    kept = sync.conversations(found, NOW, 14 * DAY, sync.CHATS)

    assert {each.key for each in kept} == {ROOM, SIGNAL}


def test_a_main_session_only_heartbeats_have_run_in_is_no_conversation():
    only_heartbeats = _heartbeat(_session(BARN_MAIN)._replace(interacted_ms=0), NOW)
    written_long_ago = _heartbeat(_session(BARN_MAIN, 30)._replace(key="agent:main:main"), NOW)
    found = {each.key: each for each in (only_heartbeats, written_long_ago)}

    assert sync.conversations(found, NOW, 14 * DAY, sync.CHATS) == []


def test_a_main_session_someone_wrote_in_is_a_conversation_named_apart_from_its_agents_room():
    written = _heartbeat(_session(BARN_MAIN), NOW)
    kept = sync.conversations({BARN_MAIN: written}, NOW, 14 * DAY, sync.CHATS)
    with db.connect() as conn:
        sync.sync(conn, [*kept, _session(BARN_ROOM)], AGENTS, openclaw_chat.NAME, {}, {})

    rows = _rows()
    assert kept == [written]
    assert (rows[sessions.channel(BARN_MAIN)].name, rows[sessions.channel(BARN_ROOM)].name) == (
        "garden - main",
        "garden",
    )


def test_sync_adds_each_conversation_named_for_its_agent_in_its_workspace():
    with db.connect() as conn:
        added, archived = sync.sync(
            conn,
            [_session(ROOM), _session(SIGNAL), _session(BARN_ROOM)],
            AGENTS,
            openclaw_chat.NAME,
            {},
            {},
        )

    assert (sorted(added), archived) == (
        sorted(sessions.channel(key) for key in (ROOM, SIGNAL, BARN_ROOM)),
        [],
    )
    rows = _rows()
    assert rows[sessions.channel(ROOM)].name == "Ada - room r00mA1"
    assert rows[sessions.channel(SIGNAL)].name == "Ada - Signal"
    assert rows[sessions.channel(BARN_ROOM)].name == "garden"
    assert rows[sessions.channel(BARN_ROOM)].metadata["cwd"] == "/srv/garden"
    assert rows[sessions.channel(ROOM)].switch_source == openclaw_chat.NAME


def test_sync_leaves_a_session_that_registered_itself_alone():
    with db.connect() as conn:
        lemons.register(conn, _session(SIGNAL), "thread-1", None, "/home/me", openclaw_chat.NAME)
        added, _ = sync.sync(conn, [_session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})
        added_later, archived = sync.sync(conn, [], AGENTS, openclaw_chat.NAME, {}, {})

    assert (added, added_later, archived) == ([], [], [])
    assert _rows()[sessions.channel(SIGNAL)].metadata["codex_thread"] == "thread-1"


def test_a_quiet_conversation_is_archived_unless_it_has_a_brief(tmp_path):
    with db.connect() as conn:
        sync.sync(conn, [_session(ROOM), _session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})
        path = brief_store.briefs_dir() / "room.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Room\n")
        attached.attach(conn, sessions.channel(ROOM), path)

        _, archived = sync.sync(conn, [], AGENTS, openclaw_chat.NAME, {}, {})

    assert archived == [sessions.channel(SIGNAL)]
    assert _rows()[sessions.channel(SIGNAL)].is_archived


def test_a_conversation_that_wakes_again_comes_back():
    with db.connect() as conn:
        sync.sync(conn, [_session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})
        sync.sync(conn, [], AGENTS, openclaw_chat.NAME, {}, {})
        added, _ = sync.sync(conn, [_session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})

    assert added == [sessions.channel(SIGNAL)]
    assert not _rows()[sessions.channel(SIGNAL)].is_archived


def test_a_conversations_lemon_is_dated_by_its_last_message():
    an_hour_ago = int(time.time() * 1000) - 3_600_000
    spoke = _session(SIGNAL)._replace(interacted_ms=an_hour_ago)
    with db.connect() as conn:
        sync.sync(conn, [spoke], AGENTS, openclaw_chat.NAME, {}, {SIGNAL: spoke})
        added = _rows()[sessions.channel(SIGNAL)].created_at
        sync.sync(
            conn,
            [spoke],
            AGENTS,
            openclaw_chat.NAME,
            {},
            {SIGNAL: spoke._replace(interacted_ms=NOW)},
        )
        sync.sync(conn, [spoke], AGENTS, openclaw_chat.NAME, {}, {SIGNAL: spoke})

    row = _rows()[sessions.channel(SIGNAL)]
    assert added == an_hour_ago / 1000
    assert (row.created_at, row.status) == (NOW / 1000, "read")  # never back, status as added


def test_a_thread_the_sync_added_is_archived_and_its_messages_bring_it_back_no_more():
    with db.connect() as conn:
        sync.sync(conn, [_session(THREAD)], AGENTS, openclaw_chat.NAME, {}, {})
        talking = _session(THREAD)._replace(interacted_ms=NOW * 2)

        _, archived = sync.sync(conn, [], AGENTS, openclaw_chat.NAME, {}, {THREAD: talking})
        again = sync.sync(conn, [], AGENTS, openclaw_chat.NAME, {}, {THREAD: talking})

    assert (archived, again) == ([sessions.channel(THREAD)], ([], []))
    assert _rows()[sessions.channel(THREAD)].is_archived


def test_agents_reads_the_cli(tmp_path):
    cli = tmp_path / "openclaw"
    cli.write_text(
        "#!/bin/sh\n"
        'echo \'[{"id": "main", "identityName": "Ada", "workspace": "/srv/agent-home", "isDefault": true},'
        ' {"id": "garden", "name": "garden", "workspace": "/srv/garden"}]\'\n'
    )
    cli.chmod(0o755)

    assert sync.agents(str(cli)) == AGENTS


def test_a_heartbeat_brings_back_no_archived_main_session():
    an_hour_ago = int(time.time() * 1000) - 3_600_000
    written = _session(BARN_MAIN)._replace(updated_ms=an_hour_ago, interacted_ms=an_hour_ago)
    later = int(time.time() * 1000) + 60_000
    with db.connect() as conn:
        sync.sync(conn, [written], AGENTS, openclaw_chat.NAME, {}, {BARN_MAIN: written})
        db.archive_channel(conn, sessions.channel(BARN_MAIN), "stale", cause="archived", by="grove")
        by_hand = sync.sync(
            conn, [written], AGENTS, openclaw_chat.NAME, {}, {BARN_MAIN: _heartbeat(written, later)}
        )

        sync.sync(conn, [written], AGENTS, openclaw_chat.NAME, {}, {})
        quiet = sync.sync(
            conn, [], AGENTS, openclaw_chat.NAME, {}, {BARN_MAIN: _heartbeat(written, later)}
        )

    assert (by_hand, quiet) == (([], []), ([], []))
    assert _rows()[sessions.channel(BARN_MAIN)].is_archived


def test_a_conversation_someone_archived_stays_archived():
    with db.connect() as conn:
        sync.sync(conn, [_session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})
        db.archive_channel(conn, sessions.channel(SIGNAL), "stale", cause="archived", by="grove")
        added, _ = sync.sync(conn, [_session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})

    assert added == []
    assert _rows()[sessions.channel(SIGNAL)].is_archived


def test_a_session_that_registers_itself_after_the_sync_added_it_is_not_archived():
    with db.connect() as conn:
        sync.sync(conn, [_session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})
    with db.connect() as other:
        lemons.register(other, _session(SIGNAL), "thread-1", None, "/home/me", openclaw_chat.NAME)
    with db.connect() as conn:
        _, archived = sync.sync(conn, [], AGENTS, openclaw_chat.NAME, {}, {})

    assert archived == []
    assert _rows()[sessions.channel(SIGNAL)].metadata["codex_thread"] == "thread-1"


def test_the_sync_holds_the_write_lock_from_its_check_to_its_write(monkeypatch):
    seen = []
    register = lemons.register

    def register_while_locked(conn, *args):
        with db.connect(timeout=0) as other:
            try:
                other.execute("UPDATE notifications SET name = name")
            except sqlite3.OperationalError as error:
                seen.append(str(error))
        return register(conn, *args)

    monkeypatch.setattr(lemons, "register", register_while_locked)
    with db.connect() as conn:
        sync.sync(conn, [_session(SIGNAL)], AGENTS, openclaw_chat.NAME, {}, {})

    assert seen == ["database is locked"]


def test_each_sync_records_a_conversations_model_and_context_use_from_the_gateway():
    first = _session(SIGNAL)._replace(
        total_tokens=30_000, context_tokens=258_400, model="gpt-5.6-terra", model_provider="openai"
    )
    later = first._replace(total_tokens=180_000, model="gpt-5.6-sol")
    with db.connect() as conn:
        sync.sync(conn, [first], AGENTS, openclaw_chat.NAME, {}, {SIGNAL: first})
        sync.sync(conn, [later], AGENTS, openclaw_chat.NAME, {}, {SIGNAL: later})
        sync.sync(
            conn, [later], AGENTS, openclaw_chat.NAME, {}, {SIGNAL: later._replace(total_tokens=0)}
        )

    metadata = _rows()[sessions.channel(SIGNAL)].metadata
    assert (metadata["model"], metadata["model_provider"]) == ("gpt-5.6-sol", "openai")
    assert (metadata["context_tokens"], metadata["context_window"]) == (180_000, 258_400)


def _flagged(channel: str) -> bool:
    return bool(_rows()[channel].metadata.get("agent_gone"))


def _synced(by_id: dict[str, sync.Agent], found: list[sessions.Session]):
    with db.connect() as conn:
        sync.sync(conn, found, by_id, "openclaw-chat", {}, {each.key: each for each in found})


def _brief_for(channel: str):
    path = brief_store.briefs_dir() / "gone.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Gone\n")
    with db.connect() as conn:
        attached.attach(conn, channel, path)
    return path


def _attached_to(channel: str):
    with db.connect() as conn:
        return attached.by_channel(conn, [channel]).get(channel)


def test_a_lemon_whose_agent_was_removed_is_marked_gone_and_keeps_its_brief():
    found = [_session(ROOM), _session(BARN_ROOM)]
    _synced(AGENTS, found)
    path = _brief_for(sessions.channel(BARN_ROOM))
    assert not _flagged(sessions.channel(BARN_ROOM))

    _synced({"main": AGENT}, found)

    assert _flagged(sessions.channel(BARN_ROOM))
    assert not _flagged(sessions.channel(ROOM))
    assert _attached_to(sessions.channel(BARN_ROOM)) == path


def test_a_removed_agents_sessions_vanishing_from_the_list_still_leaves_its_briefed_lemon_gone():
    _synced(AGENTS, [_session(ROOM), _session(BARN_ROOM)])
    path = _brief_for(sessions.channel(BARN_ROOM))

    _synced({"main": AGENT}, [_session(ROOM)])

    assert _flagged(sessions.channel(BARN_ROOM))
    assert not _rows()[sessions.channel(BARN_ROOM)].is_archived
    assert _attached_to(sessions.channel(BARN_ROOM)) == path


def test_a_removed_agents_brief_less_lemon_is_archived_as_quiet_once_its_session_vanishes():
    _synced(AGENTS, [_session(ROOM), _session(BARN_ROOM)])

    _synced({"main": AGENT}, [_session(ROOM)])

    assert _rows()[sessions.channel(BARN_ROOM)].is_archived


def test_an_empty_agent_list_marks_no_lemon_gone():
    found = [_session(ROOM), _session(BARN_ROOM)]
    _synced(AGENTS, found)

    _synced({}, found)

    assert not _flagged(sessions.channel(ROOM))
    assert not _flagged(sessions.channel(BARN_ROOM))


def test_a_lemon_whose_agent_is_back_is_no_longer_gone():
    found = [_session(BARN_ROOM)]
    _synced(AGENTS, found)
    _synced({"main": AGENT}, found)

    _synced(AGENTS, found)

    assert not _flagged(sessions.channel(BARN_ROOM))


def test_the_stand_refuses_to_send_to_a_gone_lemon_and_says_why():
    found = [_session(BARN_ROOM)]
    _synced(AGENTS, found)
    _synced({"main": AGENT}, found)

    problem = stand_lemon.say(sessions.channel(BARN_ROOM), "hello", load_config())

    assert "agent was removed" in problem


def test_nothing_is_sent_to_a_gone_lemon_by_the_chat_front_end_or_by_tell(monkeypatch):
    sent = []
    monkeypatch.setattr(openclaw_chat, "_send", lambda *args: sent.append(args))
    found = [_session(BARN_ROOM)]
    _synced(AGENTS, found)
    _synced({"main": AGENT}, found)
    row = _rows()[sessions.channel(BARN_ROOM)]

    typed = openclaw_chat.typed(row, load_config(), "hello", [])
    prompted = openclaw_chat.prompt(row, load_config(), "hello")

    assert typed == prompted == openclaw.agent_gone.MESSAGE
    assert sent == []


def test_tell_does_not_report_a_message_to_a_gone_lemon_as_read():
    found = [_session(BARN_ROOM)]
    _synced(AGENTS, found)
    _brief_for(sessions.channel(BARN_ROOM))
    _synced({"main": AGENT}, found)

    with db.connect() as conn:
        to = tell_delivery.resolve(conn, sessions.channel(BARN_ROOM))
    delivered = tell_delivery.deliver(to, "hello", "someone", wake_it=False)

    assert not delivered.will_read
    assert "agent was removed" in delivered.line


def test_tell_starts_no_scout_and_tries_no_wake_for_a_gone_lemon(monkeypatch):
    started = []
    monkeypatch.setattr(tell_delivery.openclaw_scout, "ensure", lambda *a: started.append(a))
    monkeypatch.setattr(tell_delivery, "_woken", lambda *a: started.append(a) or ("", True, False))
    found = [_session(BARN_ROOM)]
    _synced(AGENTS, found)
    _brief_for(sessions.channel(BARN_ROOM))
    _synced({"main": AGENT}, found)
    with db.connect() as conn:
        to = tell_delivery.resolve(conn, sessions.channel(BARN_ROOM))

    delivered = tell_delivery.deliver(to, "hello", "someone", wake_it=True)

    assert started == []
    assert delivered.unwakeable and not delivered.will_read
