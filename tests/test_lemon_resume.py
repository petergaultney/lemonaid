"""`lemon resume` brings back one lemon on request, whatever its brief says."""

import argparse
import time

import pytest

from lemonaid.brief import attached, identity
from lemonaid.brief import store as brief_store
from lemonaid.config import Config
from lemonaid.inbox import db, transcript
from lemonaid.messages import autoresume, autoresume_tmux, recipient, resume_cli, store, waiter
from lemonaid.messages_config import MessagesConfig


@pytest.fixture(autouse=True)
def _caller(monkeypatch):
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:caller")
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["-fish"])  # nothing runs there
    monkeypatch.setattr(transcript, "missing", lambda rows: {row.channel for row in rows if False})


@pytest.fixture
def started(monkeypatch) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        autoresume_tmux,
        "start",
        lambda row, config, text, held="": calls.append(("start", text)) or "",
    )
    monkeypatch.setattr(
        autoresume_tmux, "prompt", lambda row, config, text: calls.append(("prompt", text)) or ""
    )
    return calls


def _attach(channel: str, brief: str) -> str:
    path = brief_store.briefs_dir() / "recipient.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(brief)
    with db.connect() as conn:
        db.add(conn, channel, "", metadata={"tty": "/dev/ttys900"}, switch_source="tmux")
        attached.attach(conn, channel, path)
        return identity.ensure(conn, path)


def _stop_at_prompt(channel: str) -> None:
    with db.connect() as conn:
        conn.execute(
            "UPDATE notifications SET status = 'unread',"
            " metadata = json_set(metadata, '$.notification_type', 'permission_prompt')"
            " WHERE channel = ?",
            (channel,),
        )
        conn.commit()


def _resume(*argv: str) -> int:
    parser = argparse.ArgumentParser()
    resume_cli.add_parser(parser.add_subparsers())
    args = parser.parse_args(["resume", *argv])
    try:
        args.func(args)
    except SystemExit as exit:
        return int(exit.code or 0)

    return 0


def _posted() -> str:
    with db.connect() as conn:
        row = db.get_by_channel(conn, autoresume.CHANNEL, unread_only=False)
    return row.message if row else ""


def test_a_dead_done_lemon_is_resumed_on_a_prompt_naming_the_caller(capsys, started):
    _attach("claude:gone", "# t\n\nStatus: done\n")

    assert _resume("claude:gone") == 0
    assert started == [("start", resume_cli._PROMPT.format(who="claude:caller"))]
    assert "claude:caller resumed" in capsys.readouterr().out
    assert "claude:caller resumed" in _posted()


def test_a_deaf_lemon_is_prompted_with_the_given_text(started, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["claude"])
    _attach("claude:idle", "# t\n\nStatus: waiting\n")

    assert _resume("claude:idle", "--prompt", "check CI") == 0
    assert started == [("prompt", "check CI")]


def test_a_listening_lemon_is_left_alone(capsys, started, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["codex"])
    lemon_id = _attach("codex:live", "# t\n\nStatus: working\n")

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _resume("codex:live") == 0
        assert started == []
        assert "Nothing to resume" in capsys.readouterr().out


def test_an_idle_codex_without_a_waiter_is_prompted(capsys, started, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["codex"])
    _attach("codex:idle", "# t\n\nStatus: working\n")

    assert _resume("codex:idle") == 0
    assert len(started) == 1
    assert ".recipient, which was idle" in capsys.readouterr().out


def test_a_lemon_asking_its_user_is_not_typed_into(capsys, started, monkeypatch):
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["claude"])
    _attach("claude:asking", "# t\n\nStatus: working\n")
    with db.connect() as conn:
        db.record_turn(conn, "claude:asking", time.time() - 3600)
    _stop_at_prompt("claude:asking")

    assert _resume("claude:asking") == 1
    assert started == []
    assert "won't resume it" in capsys.readouterr().err


def test_a_codex_asking_its_user_is_not_typed_into_with_an_armed_waiter(
    capsys, started, monkeypatch
):
    monkeypatch.setattr(recipient, "harness_alive", lambda row: True)
    lemon_id = _attach("codex:asking", "# t\n\nStatus: working\n")
    with db.connect() as conn:
        db.record_turn(conn, "codex:asking", time.time())
    _stop_at_prompt("codex:asking")

    with waiter.armed(store.mailbox_for_id(lemon_id)):
        assert _resume("codex:asking") == 1

    assert started == []
    assert "won't resume it" in capsys.readouterr().err


def test_the_start_limit_applies(capsys, started, monkeypatch):
    monkeypatch.setattr(
        resume_cli, "load_config", lambda: Config(messages=MessagesConfig(autoresume_max=1))
    )
    lemon_id = _attach("claude:looping", "# t\n\nStatus: working\n")
    mailbox = store.mailbox_for_id(lemon_id)
    mailbox.mkdir(parents=True, exist_ok=True)
    (mailbox / ".autoresumed").write_text(f"{time.time() - 600} start\n")

    assert _resume("claude:looping") == 1
    assert started == []
    assert "started too often recently" in capsys.readouterr().err
    assert _posted() == ""  # a caller retrying in a loop doesn't fill the mailbox


def test_a_lemon_whose_terminal_runs_another_lemon_is_started_not_prompted(started, monkeypatch):
    """A Codex on its reused tty looked like this lemon idling there."""
    monkeypatch.setattr(recipient, "_tty_commands", lambda tty: ["codex"])
    monkeypatch.setattr(recipient.owners, "running", lambda: {"another": {"/dev/ttys900"}})
    _attach("codex:gone", "# t\n\nStatus: working\n")

    assert _resume("codex:gone") == 0
    assert [action for action, _ in started] == ["start"]


def test_a_lemon_running_on_another_terminal_is_not_started_again(capsys, started, monkeypatch):
    """Its row's tty holds only a shell, but its own process runs elsewhere."""
    monkeypatch.setattr(recipient.owners, "running", lambda: {"moved": {"/dev/ttys901"}})
    _attach("codex:moved", "# t\n\nStatus: working\n")

    assert _resume("codex:moved") == 1
    assert started == []
    assert "/dev/ttys901" in capsys.readouterr().err
