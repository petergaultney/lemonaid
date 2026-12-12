"""An OpenClaw session's docs at the start of each turn."""

import pytest

from lemonaid.config import load_config
from lemonaid.docs import index, lemons, paths, turn_start

from ..shared import configure, doc

_SESSION = "agent:main:matrix:channel:!room:example.org"


@pytest.fixture
def root(tmp_path, monkeypatch):
    root = tmp_path / "docs"
    doc(root, "packages/core.md", {"package-for": [{}]})
    doc(root, "packages/claw.md", {"package-for": [{"harness": "openclaw"}]})
    doc(root, "packages/laptop.md", {"package-for": [{"not": {"harness": "openclaw"}}]})
    doc(root, "voice.md", {"package": "core"}, "Write plainly.\n")
    doc(root, "chat.md", {"package": "claw"}, "Answer in the chat.\n")
    doc(root, "tmux.md", {"package": "laptop"}, "Open a tmux window.\n")
    doc(root, "ideas.md", {"load-when": [{"prompt": r"\bbrainstorm\b"}]}, "List three ideas.\n")
    configure([root], 'mode = "packages"\n')
    index.build([root], paths.index())
    monkeypatch.setattr(lemons, "attached_brief", lambda harness, session: "")
    monkeypatch.setattr(lemons, "kin", lambda lemon_id: ((), ()))
    return root


def _turn(transcript: str = "t1", prompt: str = "") -> str:
    base = {"at": "", "harness": "openclaw", "session": _SESSION, "mode": "packages", "event": "x"}
    data = {"session_id": transcript, "cwd": "/tmp", "prompt": prompt}
    return turn_start.turn(data, load_config(), base).context


@pytest.mark.usefixtures("root")
def test_the_first_turn_gets_the_packages_for_an_openclaw_lemon_and_later_turns_nothing():
    first = _turn()

    assert "Write plainly." in first and "Answer in the chat." in first
    assert "tmux" not in first
    assert _turn() == ""


@pytest.mark.usefixtures("root")
def test_a_prompt_trigger_gives_its_doc_at_that_turn():
    _turn()

    assert "List three ideas." in _turn(prompt="let's brainstorm names")


@pytest.mark.usefixtures("root")
def test_a_compaction_or_a_new_transcript_gives_the_packages_again():
    _turn()
    turn_start.restart("openclaw", _SESSION)

    assert "Write plainly." in _turn()
    assert _turn() == ""
    assert "Write plainly." in _turn(transcript="t2")


def test_a_doc_added_to_a_package_mid_window_comes_at_the_next_turn(root):
    _turn()
    doc(root, "dates.md", {"package": "core"}, "Write dates in full.\n")
    index.build([root], paths.index())

    assert _turn().count("delivered by lemonaid") == 1
