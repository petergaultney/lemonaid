import contextlib
import logging
import sqlite3

import pytest

from lemonaid import cli
from lemonaid.inbox import db, write_ahead


@pytest.fixture(autouse=True)
def _fixed_sqlite(monkeypatch):
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 51, 3))


def _run(monkeypatch, *words):
    monkeypatch.setattr("sys.argv", ["lemonaid", "inbox", "write-ahead", *words])
    cli.main()


def _other(**options):
    return contextlib.closing(sqlite3.connect(db.get_db_path(), **options))


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ((3, 44, 5), True),
        ((3, 44, 6), False),
        ((3, 45, 0), True),
        ((3, 50, 4), True),
        ((3, 50, 7), False),
        ((3, 51, 2), True),
        ((3, 51, 3), False),
        ((3, 53, 1), False),
    ],
)
def test_can_corrupt(version, expected):
    assert write_ahead.can_corrupt(version) is expected


def test_a_database_is_switched_only_when_asked_and_stays_switched(monkeypatch, capsys):
    _run(monkeypatch)
    _run(monkeypatch, "on")
    _run(monkeypatch)
    _run(monkeypatch, "off")

    said = [
        line.rsplit(" ", 1)[1]
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("write-ahead logging is")
    ]
    assert said == ["off", "on", "on", "off"]


def test_when_on_a_writer_and_a_reader_do_not_wait_for_each_other(monkeypatch):
    _run(monkeypatch, "on")
    with _other(timeout=0, isolation_level=None) as reader, db.connect(timeout=0) as conn:
        reader.execute("BEGIN")
        before = reader.execute("SELECT count(*) FROM notifications").fetchone()
        db.add(conn, "claude:ada", "hi")
        conn.execute("BEGIN IMMEDIATE")
        assert reader.execute("SELECT count(*) FROM notifications").fetchone() == before
        reader.execute("COMMIT")
        assert reader.execute("SELECT count(*) FROM notifications").fetchone() == (1,)


def test_switching_off_with_another_connection_open_says_what_to_stop(monkeypatch):
    _run(monkeypatch, "on")
    with _other() as reader:
        reader.execute("SELECT count(*) FROM notifications").fetchone()
        with pytest.raises(SystemExit, match="Not switched: database is locked. Every other"):
            _run(monkeypatch, "off")
        assert write_ahead.is_on(reader)


def test_an_sqlite_with_the_bug_refuses_to_switch(monkeypatch):
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 50, 4))
    with pytest.raises(SystemExit, match="can corrupt"):
        _run(monkeypatch, "on")

    with db.connect() as conn:
        assert not write_ahead.is_on(conn)


def test_a_process_with_the_bug_warns_once_when_a_database_it_already_used_is_switched(
    monkeypatch, caplog
):
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 50, 4))
    with caplog.at_level(logging.WARNING), db.connect():
        assert caplog.text == ""

    with _other() as another_process:
        write_ahead.switch(another_process, True)
    for _ in range(2):
        with caplog.at_level(logging.WARNING), db.connect():
            pass
    assert caplog.text.count("write-ahead mode") == 1
