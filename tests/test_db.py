"""Tests for lemonaid.inbox.db module."""

import sqlite3
import tempfile
import time
from pathlib import Path

from lemonaid.inbox import db


def test_connect_creates_schema():
    """connect() should create the notifications table."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            # Check table exists
            result = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='notifications'"
            ).fetchone()
            assert result is not None


def test_add_creates_notification():
    """add() should create a new notification."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            notification = db.add(
                conn,
                channel="test:123",
                message="Test notification",
                name="test-session",
                metadata={"key": "value"},
            )

            assert notification.id > 0
            assert notification.channel == "test:123"
            assert notification.message == "Test notification"
            assert notification.name == "test-session"
            assert notification.metadata == {"key": "value"}
            assert notification.status == "unread"

            # you can add already-archived notifications, too
            t = 42
            notification = db.add(
                conn,
                channel="test:456",
                message="Test notification",
                created_at=t,
                status="archived",
            )

            assert notification.created_at == t
            assert notification.status == "archived"


def test_add_upsert_updates_existing():
    """add() with upsert=True should update existing unread notification."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            # Create first notification
            n1 = db.add(conn, channel="test:123", message="First")
            first_id = n1.id

            # Create second with same channel - should update
            n2 = db.add(conn, channel="test:123", message="Second")

            assert n2.id == first_id  # Same ID
            assert n2.message == "Second"  # Updated message

            # Only one notification should exist
            unread = db.get_unread(conn)
            assert len(unread) == 1
            assert unread[0].message == "Second"


def test_add_upsert_updates_read_notification():
    """add() with upsert=True should update and reset read notification to unread."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            # Create and mark as read
            n1 = db.add(conn, channel="test:123", message="First")
            db.mark_read(conn, n1.id)

            # Verify it's read
            read_n1 = db.get(conn, n1.id)
            assert read_n1 is not None
            assert read_n1.is_read

            # Create second with upsert - should update and reset to unread
            n2 = db.add(conn, channel="test:123", message="Second")

            assert n2.id == n1.id  # Same ID (updated)
            assert n2.message == "Second"
            assert n2.status == "unread"  # Reset to unread


def test_get_unread_returns_only_unread():
    """get_unread() should only return unread notifications."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            n1 = db.add(conn, channel="test:1", message="Unread")
            n2 = db.add(conn, channel="test:2", message="Will be read")
            db.mark_read(conn, n2.id)

            unread = db.get_unread(conn)
            assert len(unread) == 1
            assert unread[0].id == n1.id


def test_mark_read():
    """mark_read() should update status and read_at."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            n = db.add(conn, channel="test:123", message="Test")
            assert not n.is_read

            db.mark_read(conn, n.id)

            updated = db.get(conn, n.id)
            assert updated is not None
            assert updated.is_read
            assert updated.read_at is not None


def test_mark_all_read_for_channel():
    """mark_all_read_for_channel() should mark all matching as read."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            db.add(conn, channel="test:aaa", message="A1", upsert=False)
            db.add(conn, channel="test:aaa", message="A2", upsert=False)
            db.add(conn, channel="test:bbb", message="B1")

            count = db.mark_all_read_for_channel(conn, "test:aaa")
            assert count == 2

            unread = db.get_unread(conn)
            assert len(unread) == 1
            assert unread[0].channel == "test:bbb"


def test_mark_all_read_for_channel_with_message():
    """mark_all_read_for_channel() should update message when provided."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            n = db.add(conn, channel="test:123", message="Waiting...")

            count = db.mark_all_read_for_channel(conn, "test:123", message="Reading file.py")
            assert count == 1

            updated = db.get(conn, n.id)
            assert updated is not None
            assert updated.is_read
            assert updated.message == "Reading file.py"


def test_notification_from_row():
    """Notification.from_row() should correctly parse database row."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        with db.connect(db_path) as conn:
            db.add(
                conn,
                channel="test:123",
                message="Test",
                name="my-session",
                metadata={"tty": "/dev/ttys001"},
            )

            row = conn.execute("SELECT * FROM notifications WHERE id = 1").fetchone()
            notification = db.Notification.from_row(row)

            assert notification.channel == "test:123"
            assert notification.message == "Test"
            assert notification.name == "my-session"
            assert notification.metadata == {"tty": "/dev/ttys001"}


def test_register_working_new_session_is_read():
    """register_working() inserts a brand-new session as read/working."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "test.db") as conn:
        n = db.register_working(
            conn,
            channel="claude:abc",
            message="Working in ~/proj",
            name="proj",
            switch_source="tmux",
        )
        assert n.id > 0
        assert n.status == "read"
        assert n.switch_source == "tmux"


def test_register_working_preserves_unread_status():
    """A session already unread (from a Stop hook) is not dismissed by a submit."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "test.db") as conn:
        db.add(conn, channel="claude:abc", message="Waiting")  # unread
        n = db.register_working(conn, channel="claude:abc", message="Working")
        assert n.status == "unread"
        assert n.message == "Working"


def test_register_working_does_not_bump_created_at():
    """Updating an existing session must not reorder it (created_at unchanged)."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "test.db") as conn:
        first = db.register_working(conn, channel="claude:abc", message="Working")
        second = db.register_working(conn, channel="claude:abc", message="Still working")
        assert second.created_at == first.created_at


def test_register_working_unarchives_to_read():
    """A submit to an archived session brings it back as read, keeping created_at."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "test.db") as conn:
        created = db.add(
            conn, channel="claude:abc", message="old", created_at=42, status="archived"
        )
        n = db.register_working(conn, channel="claude:abc", message="Working")
        assert n.status == "read"
        assert n.created_at == created.created_at == 42


def test_register_working_preserves_user_name():
    """A user-renamed session keeps its name through a working update."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "test.db") as conn:
        db.add(
            conn,
            channel="claude:abc",
            message="x",
            name="my-name",
            metadata={"auto_name": "auto"},
        )
        n = db.register_working(conn, channel="claude:abc", message="Working", name="ignored")
        assert n.name == "my-name"
        assert n.metadata["auto_name"] == "auto"


def test_tmux_location_survives_an_update_that_cannot_see_it():
    """A hook can fire from a subprocess with no TMUX_PANE.

    metadata is replaced wholesale on update, so without carrying these forward
    one such observation erases the only record of where the session was - which
    is exactly what `tmux restore` needs after a crash.
    """
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "test.db") as conn:
        db.add(
            conn,
            channel="claude:abc",
            message="first",
            metadata={"cwd": "/tmp", "tmux_session": "relay", "tmux_window": "4"},
        )
        updated = db.add(conn, channel="claude:abc", message="second", metadata={"cwd": "/tmp"})

    assert updated.metadata["tmux_session"] == "relay"
    assert updated.metadata["tmux_window"] == "4"


def test_a_newly_observed_tmux_location_wins():
    """Moving a session to another window must not be papered over by the old one."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "test.db") as conn:
        db.add(
            conn,
            channel="claude:abc",
            message="first",
            metadata={"tmux_session": "relay", "tmux_window": "4"},
        )
        updated = db.add(
            conn,
            channel="claude:abc",
            message="second",
            metadata={"tmux_session": "main", "tmux_window": "2"},
        )

    assert updated.metadata["tmux_session"] == "main"
    assert updated.metadata["tmux_window"] == "2"


def test_record_location_only_touches_the_location():
    """It runs on the watcher's poll for idle sessions; anything else would lie."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "t.db") as conn:
        added = db.add(conn, channel="claude:abc", message="hello", metadata={"cwd": "/tmp"})
        db.mark_read(conn, added.id)

        assert db.record_location(conn, "claude:abc", "relay", "4") is True

        after = db.get_by_channel(conn, "claude:abc", unread_only=False)

    assert after.metadata["tmux_session"] == "relay"
    assert after.metadata["cwd"] == "/tmp"
    assert after.message == "hello"
    assert after.status == "read"


def test_record_location_is_a_no_op_when_unchanged():
    """Every poll would otherwise be a write for every session."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "t.db") as conn:
        db.add(
            conn,
            channel="claude:abc",
            message="hello",
            metadata={"tmux_session": "relay", "tmux_window": "4"},
        )

        assert db.record_location(conn, "claude:abc", "relay", "4") is False


def test_record_location_follows_a_moved_window():
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "t.db") as conn:
        db.add(
            conn,
            channel="claude:abc",
            message="hello",
            metadata={"tmux_session": "relay", "tmux_window": "4"},
        )
        db.record_location(conn, "claude:abc", "relay", "7")

        assert db.get_by_channel(conn, "claude:abc").metadata["tmux_window"] == "7"


def test_record_location_keeps_the_session_order_through_a_hook_update():
    """A hook doesn't see the order, and must not erase what restore sorts by."""
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "t.db") as conn:
        db.add(conn, channel="claude:abc", message="hello", metadata={"cwd": "/tmp"})
        db.record_location(
            conn, "claude:abc", "relay", "4", session_order=(1700000000, 1690000000, 7)
        )
        db.add(conn, channel="claude:abc", message="again", metadata={"cwd": "/tmp"})

        after = db.get_by_channel(conn, "claude:abc", unread_only=False)

    assert after.metadata["tmux_session_order"] == [1700000000, 1690000000, 7]


def test_record_location_ignores_an_unknown_channel():
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "t.db") as conn:
        assert db.record_location(conn, "claude:nope", "relay", "1") is False


def test_record_model_is_preserved_by_later_notifications():
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "t.db") as conn:
        db.add(conn, channel="claude:abc", message="first", metadata={"cwd": "/tmp"})
        assert db.record_model(conn, "claude:abc", "anthropic", "claude-opus-5-5") is True
        updated = db.add(
            conn,
            channel="claude:abc",
            message="second",
            metadata={"cwd": "/tmp"},
        )

    assert updated.metadata["model_provider"] == "anthropic"
    assert updated.metadata["model"] == "claude-opus-5-5"


def test_record_context_keeps_a_known_window_when_a_reading_lacks_one():
    with tempfile.TemporaryDirectory() as tmpdir, db.connect(Path(tmpdir) / "t.db") as conn:
        db.add(conn, channel="claude:abc", message="first", metadata={"cwd": "/tmp"})
        assert db.record_context(conn, "claude:abc", 1_000, 200_000) is True
        assert db.record_context(conn, "claude:abc", 1_000, 0) is False
        assert db.record_context(conn, "claude:abc", 2_000, 0) is True
        updated = db.add(conn, channel="claude:abc", message="second", metadata={"cwd": "/tmp"})

    assert updated.metadata["context_tokens"] == 2_000
    assert updated.metadata["context_window"] == 200_000


def test_a_model_or_context_reading_keeps_metadata_written_since_it_read_the_row(
    tmp_path, monkeypatch
):
    path = tmp_path / "t.db"
    with db.connect(path) as conn:
        db.add(conn, channel="openclaw:x", message="m", metadata={"codex_thread": "old"})
    read = db.get_by_channel
    pending = [{"codex_thread": "new"}]

    def read_then_reregister(conn, channel, unread_only=True):
        found = read(conn, channel, unread_only)
        if pending:
            with db.connect(path) as other:
                db.add(other, channel="openclaw:x", message="m", metadata=pending.pop())
        return found

    monkeypatch.setattr(db, "get_by_channel", read_then_reregister)
    with db.connect(path) as conn:
        db.record_model(conn, "openclaw:x", "openai", "gpt-5.6-sol")
        db.record_context(conn, "openclaw:x", 1_000, 200_000)
        metadata = read(conn, "openclaw:x", unread_only=False).metadata

    assert (metadata["codex_thread"], metadata["model"], metadata["context_tokens"]) == (
        "new",
        "gpt-5.6-sol",
        1_000,
    )


def test_update_message_leaves_a_pending_question_alone(tmp_path):
    with db.connect(tmp_path / "test.db") as conn:
        db.add(
            conn, "claude:ask", "Smoke test?", metadata={"notification_type": "PermissionRequest"}
        )
        db.add(conn, "claude:done", "Waiting", metadata={"notification_type": "Stop"})

        assert db.update_message(conn, "claude:ask", "Running kubectl") == 0
        assert db.update_message(conn, "claude:done", "Running kubectl") == 1
        asked = db.get_by_channel(conn, "claude:ask")
        db.record_turn(conn, "claude:ask", asked.created_at - 1)
        db.mark_read(conn, asked.id)
        assert db.update_message(conn, "claude:ask", "Running kubectl") == 0
        db.record_turn(conn, "claude:ask", asked.created_at + 5)
        assert db.update_message(conn, "claude:ask", "Running kubectl") == 1


def test_a_prompt_asks_only_while_it_can_still_be_answered(tmp_path):
    with db.connect(tmp_path / "test.db") as conn:
        row = db.add(
            conn, "claude:ask", "Run it?", metadata={"notification_type": "permission_prompt"}
        )
        assert db.get(conn, row.id).asks
        db.mark_read(conn, row.id)
        assert not db.get(conn, row.id).asks  # no open turn on record
        db.record_turn(conn, "claude:ask", row.created_at - 1)
        assert db.get(conn, row.id).asks
        db.snooze(conn, row.id, row.created_at + 3600)
        assert not db.get(conn, row.id).asks


def test_a_new_process_connects_while_another_holds_a_write_lock(tmp_path):
    path = tmp_path / "busy.db"
    with db.connect(path):
        pass
    db._initialized_dbs.discard(path)  # as in a newly started process
    writer = sqlite3.connect(path)
    writer.execute("BEGIN IMMEDIATE")  # another process mid-write
    try:
        started = time.monotonic()
        with db.connect(path) as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] > 0

        assert time.monotonic() - started < 1
    finally:
        writer.rollback()
        writer.close()


def test_mark_read_through_keeps_a_report_newer_than_what_was_seen_unread(tmp_path):
    with db.connect(tmp_path / "test.db") as conn:
        seen = db.add(conn, channel="claude:ada", message="first", name="ada", metadata={})
        db.add(conn, "claude:ada", "second", "ada", {}, created_at=seen.created_at + 5)

        assert db.mark_read_through(conn, "claude:ada", seen.created_at) == 0
        assert db.get_by_channel(conn, "claude:ada", unread_only=False).is_unread

        assert db.mark_read_through(conn, "claude:ada", seen.created_at + 5) == 1
        assert db.get_by_channel(conn, "claude:ada", unread_only=False).is_read
