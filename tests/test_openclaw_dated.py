"""An OpenClaw lemon's time is its conversation's newest message, read from the conversation
whenever the gateway says the session changed."""

import time

from lemonaid.front_end import openclaw_chat
from lemonaid.harness.openclaw import dated, sessions, sync
from lemonaid.inbox import db

AGENTS = {"main": sync.Agent("main", "Ada", "/srv/agent-home", True)}
SIGNAL = "agent:main:signal:direct:uuid:abc"
CHANNEL = sessions.channel(SIGNAL)


def _session(updated_ms: int, interacted_ms: int) -> sessions.Session:
    return sessions.Session(SIGNAL, "id", "main", "direct", "done", updated_ms, 0, 0, interacted_ms)


def _reader(at: float, asked: list[str]) -> dated.NewestMessage:
    def newest(session_key: str, since: float) -> float:
        asked.append(session_key)
        return at if at > since else 0.0

    return newest


def _sync(found: sessions.Session, newest: dated.NewestMessage) -> None:
    with db.connect() as conn:
        sync.sync(conn, [found], AGENTS, openclaw_chat.NAME, {}, {SIGNAL: found}, newest=newest)


def _time() -> float:
    with db.connect() as conn:
        row = db.get_by_channel(conn, CHANNEL, unread_only=False)
    assert row is not None
    return row.created_at


def test_a_message_posted_into_the_conversation_dates_its_lemon():
    """A cron job's message moves the session's clock but not its last interaction."""
    now = time.time()
    spoke, posted = now - 3 * 86_400, now - 60
    _sync(_session(int(spoke * 1000), int(spoke * 1000)), _reader(spoke, []))

    _sync(_session(int(posted * 1000), int(spoke * 1000)), _reader(posted, []))

    assert _time() == posted


def test_a_conversation_is_read_again_only_after_its_session_changes():
    now = time.time()
    asked: list[str] = []
    found = _session(int(now * 1000) - 60_000, int(now * 1000) - 120_000)
    _sync(found, _reader(now - 120, asked))
    _sync(found, _reader(now - 30, asked))

    _sync(found._replace(updated_ms=found.updated_ms + 1), _reader(now - 30, asked))

    assert (asked, _time()) == ([SIGNAL, SIGNAL], now - 30)


def test_a_heartbeat_leaves_the_lemons_time_where_its_last_message_put_it():
    now = time.time()
    spoke = now - 3600
    _sync(_session(int(spoke * 1000), int(spoke * 1000)), _reader(spoke, []))

    _sync(_session(int(now * 1000), int(spoke * 1000)), _reader(0.0, []))

    assert _time() == spoke


def test_a_conversation_that_cant_be_read_is_dated_by_its_last_interaction_and_read_again():
    now = time.time()
    spoke = now - 3600
    asked: list[str] = []

    def unreadable(session_key: str, since: float) -> float:
        asked.append(session_key)
        raise OSError("the gateway is restarting")

    found = _session(int(now * 1000), int(spoke * 1000))
    _sync(found, unreadable)
    _sync(found, _reader(now - 10, asked))

    assert (asked, _time()) == ([SIGNAL, SIGNAL], now - 10)


def test_no_write_lock_is_held_while_a_conversation_is_read(tmp_path):
    """Another lemon's write must not wait on the gateway."""
    now = time.time()
    other = "agent:main:signal:direct:uuid:def"
    found = [
        _session(int(now * 1000), int(now * 1000)),
        _session(int(now * 1000), int(now * 1000))._replace(key=other),
    ]
    wrote: list[bool] = []

    def newest(session_key: str, since: float) -> float:
        with db.connect(timeout=0.1) as elsewhere:
            db.register_working(elsewhere, f"claude:{session_key[-3:]}", "", name="elsewhere")
        wrote.append(True)
        return now - 5

    with db.connect() as conn:
        sync.sync(conn, found, AGENTS, openclaw_chat.NAME, {}, {f.key: f for f in found})
        sync.sync(
            conn,
            found,
            AGENTS,
            openclaw_chat.NAME,
            {},
            {f.key: f._replace(updated_ms=f.updated_ms + 1) for f in found},
            newest=newest,
        )

    assert wrote == [True, True]
