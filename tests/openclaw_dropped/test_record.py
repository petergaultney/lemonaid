from lemonaid.front_end import openclaw_chat
from lemonaid.harness.openclaw import dropped, lemons, sessions
from lemonaid.inbox import db, no_turn

from .shared import KEY, NOW_MS, TURN_ENDED_MS, session


def _lemon(turn_ended_ms: int | None) -> None:
    with db.connect() as conn:
        lemons.register(conn, session(0), "", None, "/srv", openclaw_chat.NAME)
        if turn_ended_ms is not None:
            db.record_turn_times(
                conn,
                sessions.channel(KEY),
                None,
                (turn_ended_ms - 60_000) / 1000,
                turn_ended_ms / 1000,
            )


def _reason() -> str:
    with db.connect() as conn:
        row = db.get_by_channel(conn, sessions.channel(KEY), unread_only=False)
    assert row is not None
    return no_turn.reason(row)


def test_a_dropped_message_is_recorded_once_on_the_lemon():
    _lemon(TURN_ENDED_MS)
    found = {KEY: session(NOW_MS - 120_000)}

    first = dropped.record(found, NOW_MS, lambda key: "user")
    again = dropped.record(found, NOW_MS + 60_000, lambda key: "user")

    assert first == [dropped.Dropped(KEY, NOW_MS - 120_000)]
    assert again == []
    assert "started no turn" in _reason()


def test_a_conversation_found_already_answered_drops_nothing():
    _lemon(None)  # just discovered: no turn recorded yet

    assert dropped.record({KEY: session(NOW_MS - 120_000)}, NOW_MS, lambda key: "assistant") == []
    assert _reason() == ""


def test_nothing_is_recorded_when_the_conversation_cannot_be_read():
    _lemon(TURN_ENDED_MS)

    def unreadable(key: str) -> str:
        raise OSError("gateway down")

    assert dropped.record({KEY: session(NOW_MS - 120_000)}, NOW_MS, unreadable) == []
    assert _reason() == ""
