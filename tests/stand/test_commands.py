"""The commands a lemon's page offers, asked of its harness and kept a few minutes."""

import pytest

from lemonaid import slash
from lemonaid.inbox import db
from lemonaid.slash.entry import Command
from lemonaid.stand import commands


@pytest.fixture(autouse=True)
def nothing_kept(monkeypatch):
    monkeypatch.setattr(commands, "_kept", {})


def _lemon(channel: str, cwd: str) -> None:
    with db.connect() as conn:
        db.register_working(
            conn, channel, "", name="x", metadata={"cwd": cwd}, switch_source="tmux"
        )


def test_lemons_in_one_directory_ask_claude_once(monkeypatch, tmp_path):
    asked = []

    def read(cwd, notes, timeout):
        asked.append(cwd)
        return [Command("/compact", "", "Free up context")]

    monkeypatch.setattr(slash.claude, "read", read)
    _lemon("claude:one", str(tmp_path))
    _lemon("claude:two", str(tmp_path))

    first, second = commands.of("claude:one"), commands.of("claude:two")

    assert (
        first
        == second
        == {
            "commands": [
                {
                    "text": "/compact",
                    "hint": "",
                    "about": "Free up context",
                    "note": "",
                    "choices": [],
                }
            ],
            "problem": "",
        }
    )
    assert asked == [tmp_path]


def test_a_harness_that_cannot_say_is_asked_again_next_time(monkeypatch, tmp_path):
    def read(cwd, notes, timeout):
        raise OSError("claude is not on this machine's PATH")

    monkeypatch.setattr(slash.claude, "read", read)
    _lemon("claude:one", str(tmp_path))

    assert commands.of("claude:one") == {
        "commands": [],
        "problem": "claude is not on this machine's PATH",
    }
    assert commands._kept == {}


def test_a_lemon_lemonaid_cannot_ask_says_why(tmp_path):
    _lemon("opencode:one", str(tmp_path))

    assert commands.of("opencode:one")["problem"] == "lemonaid can't list opencode's commands"
    assert commands.of("claude:gone")["problem"] == "No live lemon on claude:gone"
