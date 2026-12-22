"""What a lemon page's status line is told about its lemon."""

import pytest

from lemonaid.brief import pr
from lemonaid.config import Config, TuiConfig
from lemonaid.harness.claude import statusline
from lemonaid.inbox import context_use, db
from lemonaid.stand import lemon, status_line

_METADATA = {
    "cwd": "/w/thing/",
    "git_branch": "fix/it",
    "model": "claude-opus-5-5",
    "session_id": "abc",
    "context_tokens": 180_000,
    "context_window": 1_000_000,
}


def _row(channel: str = "claude:abc", **metadata: object) -> db.Notification:
    with db.connect() as conn:
        db.register_working(conn, channel, "", metadata={**_METADATA, **metadata})
        row = db.get_by_channel(conn, channel, unread_only=False)
    assert row is not None
    return row


def test_a_claude_lemon_is_asked_when_its_status_line_hook_says(tmp_path, monkeypatch):
    monkeypatch.setattr(statusline, "LAST_MESSAGE_TIME_DIR", tmp_path)
    (tmp_path / "abc.txt").write_text("1000.5")

    shown = status_line.of(_row(), Config())

    assert (shown["place"], shown["branch"], shown["model"]) == ("thing", "fix/it", "Opus 5.5")
    assert shown["asked"] == 1000.5


def test_without_a_threshold_context_is_the_share_of_the_window():
    shown = status_line.of(_row(), Config())

    assert (shown["context"], shown["context_color"]) == ("18%", "")
    assert shown["context_detail"] == "180,000 of 1,000,000 tokens"


def test_with_a_threshold_context_is_what_the_grove_shows():
    thresholds = {"claude": context_use.Threshold(share=0.6)}

    shown = status_line.of(_row(), Config(tui=TuiConfig(context_threshold=thresholds)))

    assert shown["context"] == "30%"
    assert shown["context_color"].startswith("#")


def test_other_harnesses_are_asked_when_their_turn_started():
    assert status_line.of(_row("codex:abc", turn_started_at=12.0), Config())["asked"] == 12.0


@pytest.mark.parametrize("started", ["unknown", float("nan"), float("inf"), -1, [1]])
def test_a_malformed_start_time_is_left_out_and_the_page_still_loads(started):
    _row("codex:abc", turn_started_at=started)

    assert lemon.view("codex:abc", Config(), pr.no_state)["line"]["asked"] == 0
