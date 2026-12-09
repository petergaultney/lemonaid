"""A bookmark shares its pane with whatever runs there, and runs nothing itself."""

import time

from lemonaid.bookmark import marks
from lemonaid.brief import attached
from lemonaid.grove.source import blocks
from lemonaid.inbox import db, ended, self_session
from lemonaid.places import inbox_cleanup
from lemonaid.restore import loss

_PANE = {
    "tty": "/dev/ttys042",
    "tmux_session": "work",
    "tmux_window": "1",
    "tmux_socket": "/tmp/test.sock",
    "tmux_session_order": [100, 90, 2],
    "tmux_pane_identity": ["%7", 90],
    "cwd": "/work",
}
_MARK = "mark:abc"


def _rows(conn, *, lemon_first: bool = True) -> tuple[db.Notification, db.Notification]:
    order = [("claude:lemon", "lemon"), (_MARK, "logs")]
    made = {
        channel: db.add(
            conn, channel, "", name=name, metadata=dict(_PANE), switch_source="tmux", status="read"
        )
        for channel, name in (order if lemon_first else order[::-1])
    }
    return made["claude:lemon"], made[_MARK]


def test_a_bookmark_made_in_a_lemons_pane_is_not_a_newer_occupant():
    with db.connect() as conn:
        lemon, _ = _rows(conn)
        assert not db.newer_on_tty(conn, lemon)


def test_marking_a_pane_unread_leaves_its_bookmark_read():
    with db.connect() as conn:
        _rows(conn)
        assert db.mark_unread_by_tty(conn, "/dev/ttys042") == 1
        assert db.get_by_channel(conn, _MARK, unread_only=False).status == "read"


def test_a_lemon_finds_itself_in_a_pane_it_shares_with_a_bookmark():
    with db.connect() as conn:
        _rows(conn)
        where = self_session.PaneLocation("/dev/ttys042", "work", "1")
        assert self_session.resolve(conn, where) == ("claude:lemon", "")


def test_a_waiting_brief_is_never_handed_to_a_bookmark():
    with db.connect() as conn:
        _rows(conn, lemon_first=False)
        assert attached._first_lemon_after(conn, "work", "1", ["claude:older"]) == "claude:lemon"


def test_restore_never_counts_a_bookmark_as_a_lemon_to_bring_back():
    with db.connect() as conn:
        _rows(conn)
        assert [row.channel for row in loss.candidates(conn)] == ["claude:lemon"]


def test_a_tossed_place_archives_its_bookmarks():
    with db.connect() as conn:
        _, mark = _rows(conn)
    inbox_cleanup.finish(inbox_cleanup.Snapshot([], [mark]))
    with db.connect() as conn:
        row = db.get_by_channel(conn, _MARK, unread_only=False)
    assert row is not None and row.status == "archived"
    assert ended.cause(row.metadata) == ended.TOSSED


def test_a_tree_keeps_its_letter_for_its_lemon_over_an_older_bookmark():
    lemon = blocks.Lemon(
        channel="claude:lemon",
        notification_id=1,
        name="lemon",
        brief_id="",
        status="",
        working=False,
        quiet=True,
        model="",
        provider="",
        context="",
        emoji="",
        pinned=False,
        born=time.time(),
        session="work",
        window="2",
        hidden=False,
    )
    mark = blocks.dataclasses.replace(
        lemon, channel=_MARK, born=0.0, window="1", bookmark=marks.is_bookmark(_MARK)
    )
    assert [each.channel for each in blocks.main_first([mark, lemon])] == ["claude:lemon", _MARK]
