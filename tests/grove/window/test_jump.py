import contextlib
import sqlite3

import pytest

from lemonaid import go, handlers
from lemonaid.config import load_config
from lemonaid.grove.window import jump, turns
from lemonaid.inbox import db, ended


def _to(channel, known=None, step=lambda _: None, acting=contextlib.nullcontext):
    return jump.to(channel, "/dev/ttys004", load_config(), known, acting, step)


def _jump(monkeypatch, source: str, problem: str = "", pane: bool | None = True, lost=False):
    with db.connect() as conn:
        db.add(conn, "claude:j", "hi", "jumper", {"tty": "/dev/ttys777"}, switch_source=source)
    went = []
    monkeypatch.setattr(go, "jump_problems", lambda rows: {"claude:j": problem} if problem else {})
    monkeypatch.setattr(ended, "lost", lambda _metadata: lost)
    monkeypatch.setattr(handlers, "check_pane_exists_by_tty", lambda *_args: pane)
    monkeypatch.setattr(go, "jump_tmux", lambda found, client: went.append(("tmux", client)))
    monkeypatch.setattr(
        handlers,
        "handle_notification",
        lambda metadata, _config, switch_source: (
            went.append((switch_source, metadata["channel"])) or True
        ),
    )
    return _to("claude:j"), went


def test_a_tmux_lemon_in_its_pane_switches_the_client_the_window_was_summoned_over(monkeypatch):
    assert _jump(monkeypatch, "tmux") == ("", [("tmux", "/dev/ttys004")])


def test_a_tmux_lemon_whose_pane_is_gone_is_resumed_by_its_front_end(monkeypatch):
    assert _jump(monkeypatch, "tmux", "pane gone", pane=False) == ("", [("tmux", "claude:j")])


def test_a_lemon_lost_with_its_server_or_in_a_pane_that_cant_be_told_apart_is_not_resumed(
    monkeypatch,
):
    lost = _jump(monkeypatch, "tmux", "lost with its tmux server", pane=False, lost=True)
    assert lost == ("Can't jump to jumper: lost with its tmux server", [])
    assert _jump(monkeypatch, "tmux", "ambiguous", pane=True)[1] == []
    assert _jump(monkeypatch, "tmux", "can't check", pane=None)[1] == []


def test_a_lemon_in_another_terminal_is_shown_by_its_front_end(monkeypatch):
    assert _jump(monkeypatch, "wezterm", pane=None)[1] == [("wezterm", "claude:j")]
    assert _jump(monkeypatch, "cmux", pane=None)[1] == [("cmux", "claude:j")]


def test_a_front_end_that_cant_show_the_lemon_says_so(monkeypatch):
    with db.connect() as conn:
        db.add(conn, "claude:k", "hi", "stuck", {}, switch_source="wezterm")
    monkeypatch.setattr(handlers, "handle_notification", lambda *_args, **_kw: False)

    assert _to("claude:k") == "Could not switch to stuck"


def _known(**metadata):
    with db.connect() as conn:
        db.add(
            conn, "claude:m", "hi", "maple", {"tty": "/dev/ttys7"} | metadata, switch_source="tmux"
        )
        return db.get_by_channel(conn, "claude:m", unread_only=False)


def _locked(*_args, **_kw):
    error = sqlite3.OperationalError("database is locked")
    error.sqlite_errorcode = sqlite3.SQLITE_BUSY
    raise error


def _locked_at_first(monkeypatch):
    connect = db.connect

    def once(*args, **kw):
        monkeypatch.setattr(db, "connect", connect)
        _locked()

    monkeypatch.setattr(db, "connect", once)


def test_a_lemon_whose_row_is_in_memory_is_switched_to_while_the_database_is_locked(monkeypatch):
    known, went, reached = _known(), [], []
    monkeypatch.setattr(go, "jump_problems", lambda _rows: {})
    monkeypatch.setattr(go, "jump_tmux", lambda found, client: went.append((found, client)))
    monkeypatch.setattr(db, "connect", _locked)

    assert _to("claude:m", known, reached.append) == ""
    assert went == [(known, "/dev/ttys004")]
    assert reached == ["database gave no answer", "pane checked", "client switched"]


def _moved(monkeypatch, problems):
    """A row as loaded before its lemon moved to another pane, and the panes then switched to."""
    stale, went = _known(), []
    with db.connect() as conn:
        conn.execute(
            "UPDATE notifications SET metadata = ? WHERE channel = 'claude:m'",
            ('{"tty": "/dev/ttys9"}',),
        )
        conn.commit()
    monkeypatch.setattr(
        go,
        "jump_problems",
        lambda rows: {
            row.channel: problems[row.metadata["tty"]]
            for row in rows
            if row.metadata["tty"] in problems
        },
    )
    monkeypatch.setattr(go, "jump_tmux", lambda found, _client: went.append(found.metadata["tty"]))
    return stale, went


def test_a_lemon_that_left_a_pane_still_open_is_found_where_it_is_now(monkeypatch):
    stale, went = _moved(monkeypatch, {})

    assert _to("claude:m", stale) == ""
    assert went == ["/dev/ttys9"]


def test_a_row_in_memory_whose_pane_is_gone_waits_for_the_locked_database(monkeypatch):
    stale, went = _moved(monkeypatch, {"/dev/ttys7": "pane gone"})
    _locked_at_first(monkeypatch)

    assert _to("claude:m", stale) == ""
    assert went == ["/dev/ttys9"]


def test_a_jump_a_newer_one_replaced_switches_nothing(monkeypatch):
    went = []
    monkeypatch.setattr(go, "jump_problems", lambda _rows: {})
    monkeypatch.setattr(go, "jump_tmux", lambda *_args: went.append("tmux"))
    _known()
    taken = turns.Turns()
    older = taken.take()
    taken.take()

    with pytest.raises(turns.Superseded):
        _to("claude:m", acting=lambda: taken.acting(older))
    assert went == []


def test_a_locked_database_is_a_reason_not_an_error(monkeypatch):
    monkeypatch.setattr(db, "connect", _locked)

    assert _to("claude:m") == "Could not switch to claude:m: database is locked"


def test_a_database_that_cant_be_read_is_a_reason_even_with_the_row_in_memory(
    monkeypatch, tmp_path
):
    known, went = _known(), []
    monkeypatch.setattr(go, "jump_problems", lambda _rows: {})
    monkeypatch.setattr(go, "jump_tmux", lambda *_args: went.append("tmux"))
    broken = tmp_path / "broken.db"
    broken.write_text("not a database" * 100)
    monkeypatch.setattr(db, "get_db_path", lambda: broken)

    assert _to("claude:m", known) == "Could not switch to maple: file is not a database"
    assert went == []


def test_a_write_lock_held_by_another_connection_counts_as_locked(monkeypatch):
    known, went = _known(), []
    monkeypatch.setattr(go, "jump_problems", lambda _rows: {})
    monkeypatch.setattr(go, "jump_tmux", lambda *_args: went.append("tmux"))
    with contextlib.closing(sqlite3.connect(db.get_db_path())) as writer:
        writer.execute("BEGIN EXCLUSIVE")
        assert _to("claude:m", known) == ""
    assert went == ["tmux"]
