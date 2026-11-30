"""pith's reply rows against the real `lemonaid inbox` commands, with an inbox of the test's
own: the contract `pith.host` relies on (the id `inbox add` prints, `inbox get --json`, and
`inbox read --channel` on a row that was never shown)."""

import json
import stat
import subprocess
import sys

import pytest

from pith.comments import notice


@pytest.fixture
def real_lemonaid(tmp_path, monkeypatch):
    database = tmp_path / "inbox.db"
    command = tmp_path / "real-lemonaid"
    command.write_text(
        f'#!/bin/sh\nLEMONAID_DB={database} exec {sys.executable} -m lemonaid "$@"\n'
    )
    command.chmod(command.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PITH_LEMONAID", str(command))
    return command


def _row(command, channel: str) -> dict:
    listed = subprocess.run([command, "inbox", "list", "--json"], capture_output=True, text=True)
    return next((r for r in json.loads(listed.stdout) if r["channel"] == channel), {})


def test_replies_show_under_the_lemon_and_a_dismissal_holds(tmp_path, real_lemonaid) -> None:
    path = tmp_path / "guide.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")
    shown = _row(real_lemonaid, notice.channel(path, "claude:a"))
    subprocess.run(
        [real_lemonaid, "inbox", "read", "--channel", notice.channel(path, "claude:a")],
        check=True,
        capture_output=True,
    )

    notice.replied(path, "A (Author)", "Second", "two", lemon="claude:a")

    again = _row(real_lemonaid, notice.channel(path, "claude:a"))
    assert (shown["name"], shown["metadata"]["under"], shown["metadata"]["comments"]) == (
        "↳ 💬 guide.md · 1 unread",
        "claude:a",
        ["First"],
    )
    assert notice.unread_ids(path) == ["Second"]
    assert (again["name"], again["metadata"]["comments"]) == (
        "↳ 💬 guide.md · 1 unread",
        ["Second"],
    )


def test_reading_every_reply_marks_the_row_read(tmp_path, real_lemonaid) -> None:
    path = tmp_path / "guide.md"
    notice.replied(path, "A (Author)", "First", "one", lemon="claude:a")

    notice.seen(path, ["First"])

    assert _row(real_lemonaid, notice.channel(path, "claude:a")) == {}


def test_a_row_never_shown_can_be_marked_read(tmp_path, real_lemonaid) -> None:
    from pith import host

    host.read_row(notice.channel(tmp_path / "never.md", "claude:a"))
