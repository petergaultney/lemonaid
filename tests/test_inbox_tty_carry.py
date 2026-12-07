from lemonaid.inbox import db


def _add(conn, metadata):
    return db.add(
        conn,
        "claude:abc12345",
        "done",
        "a lemon",
        {"cwd": "/work", "session_id": "abc12345", **metadata},
        switch_source="tmux",
    )


def test_observation_without_a_tty_keeps_the_recorded_one():
    with db.connect() as conn:
        _add(conn, {"tty": "/dev/ttys074", "tmux_pane_identity": ["%1", 10]})

        _add(conn, {})  # a hook that fires after its terminal has gone

        assert db.get_by_channel(conn, "claude:abc12345", unread_only=False).metadata["tty"] == (
            "/dev/ttys074"
        )


def test_observation_with_a_tty_replaces_the_recorded_one():
    with db.connect() as conn:
        _add(conn, {"tty": "/dev/ttys074"})

        _add(conn, {"tty": "/dev/ttys080"})

        assert db.get_by_channel(conn, "claude:abc12345", unread_only=False).metadata["tty"] == (
            "/dev/ttys080"
        )
