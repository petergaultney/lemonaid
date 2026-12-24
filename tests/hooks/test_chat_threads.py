"""A chat message that starts with `t:` is saved as a thread in the lemon's brief."""

import io
import json
from pathlib import Path

import pytest

from lemonaid.brief import attached, threads
from lemonaid.brief import store as brief_store
from lemonaid.docs import hook
from lemonaid.hooks import chat_threads
from lemonaid.inbox import db

_SESSION = "abcd1234-1111-2222-3333-444455556666"


@pytest.fixture
def brief() -> Path:
    path = brief_store.briefs_dir() / "lemon.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# lemon\n")
    with db.connect() as conn:
        db.add(conn, "claude:abcd1234", "", metadata={"session_id": _SESSION})
        attached.attach(conn, "claude:abcd1234", path)
    return path


def _submit(monkeypatch, capsys, prompt: str, **extra) -> str:
    """What the hook tells the lemon when its user sends *prompt*."""
    data = {"hook_event_name": "UserPromptSubmit", "session_id": _SESSION, "prompt": prompt}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({**data, **extra})))
    hook.handle("claude", chat_threads.note)
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def test_the_message_is_saved_and_the_lemon_told_where_to_reply(brief, monkeypatch, capsys):
    note = _submit(monkeypatch, capsys, "T: Why 30 seconds?\n\nIt seems long.")

    [entry] = threads.entries(brief.read_text())
    assert entry.turns[0].text == "Why 30 seconds?\n\nIt seems long."
    assert entry.waiting
    assert "as T1" in note
    assert "lemonaid brief reply --self 1 -" in note


@pytest.mark.parametrize("prompt", ["Why?", "t:", "t:foo", "at: noon", "Look at t: here", ""])
def test_any_other_message_is_left_alone(brief, monkeypatch, capsys, prompt):
    assert _submit(monkeypatch, capsys, prompt) == ""
    assert threads.entries(brief.read_text()) == ()


def test_a_subagents_prompt_is_left_alone(brief, monkeypatch, capsys):
    assert _submit(monkeypatch, capsys, "t: Why?", agent_id="a1") == ""


def test_a_lemon_without_a_brief_is_told_it_was_not_saved(monkeypatch, capsys):
    assert "you have no brief" in _submit(monkeypatch, capsys, "t: Why?")
