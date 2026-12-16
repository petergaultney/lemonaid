"""`holds` says whether a session's own Claude process has its tty's foreground."""

import pytest

from lemonaid.harness.claude import live_sessions, session_socket

START = "Fri Dec 11 14:11:30 2026"
SESSION = session_socket.Session(
    42, "abc123", "/work", "/tmp/sock", proc_start="Fri Dec 11 19:11:30 2026"
)


def _ps(monkeypatch, stat: str, started: str = START, tty: str = "ttys001") -> None:
    monkeypatch.setattr(session_socket, "live", lambda: [SESSION])
    monkeypatch.setattr(
        live_sessions, "_listing", lambda pids, columns: f"42 {tty} {stat} {started} claude --x\n"
    )


@pytest.mark.parametrize(
    "stat, started, tty, held",
    [
        ("S+", START, "ttys001", True),
        ("S", START, "ttys001", False),  # alive on the tty but not in its foreground
        ("S+", "garbage in the start", "ttys001", False),
        ("S+", START, "ttys002", False),
    ],
)
def test_the_process_must_hold_the_tty_foreground(
    monkeypatch, stat, started, tty, held, monkeypatch_tz
):
    _ps(monkeypatch, stat, started, tty)

    assert live_sessions.holds("abc123", "/dev/ttys001") is held


@pytest.fixture
def monkeypatch_tz(monkeypatch):
    import time

    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.delenv("TZ")
    time.tzset()


def test_a_session_that_is_gone_holds_nothing(monkeypatch):
    monkeypatch.setattr(session_socket, "live", lambda: [])

    assert live_sessions.holds("abc123", "/dev/ttys001") is False
