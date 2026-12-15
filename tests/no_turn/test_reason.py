from lemonaid.front_end import openclaw_chat
from lemonaid.harness.openclaw import lemons, sessions
from lemonaid.inbox import db, no_turn

KEY = "agent:garden:dashboard:5a1d"
CHANNEL = sessions.channel(KEY)
AT = 1_796_090_000.0
FOUND = sessions.Session(KEY, "sid-1", "garden", "direct", "done", 0, 0, 0)


def _row(**turns: float) -> db.Notification:
    with db.connect() as conn:
        lemons.register(conn, FOUND, "", None, "/srv", openclaw_chat.NAME)
        no_turn.record(conn, CHANNEL, AT, "it started no turn")
        if turns:
            db.record_turn_times(
                conn, CHANNEL, turns.get("mid"), turns.get("started", 0), turns.get("ended", 0)
            )
        row = db.get_by_channel(conn, CHANNEL, unread_only=False)
    assert row is not None
    return row


def test_a_message_after_the_last_turn_gives_its_reason():
    assert no_turn.reason(_row(started=AT - 600, ended=AT - 540)) == "it started no turn"


def test_a_later_turn_ends_the_reason():
    assert no_turn.reason(_row(started=AT + 5, ended=AT + 60)) == ""


def test_a_turn_in_progress_ends_the_reason():
    assert no_turn.reason(_row(mid=AT + 5, started=AT + 5)) == ""
