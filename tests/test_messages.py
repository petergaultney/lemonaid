"""File messages travel by attached lemon channel without consulting tmux."""

import argparse
import io
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from lemonaid.brief import attached, identity, lemon
from lemonaid.brief import store as brief_store
from lemonaid.inbox import db, self_session
from lemonaid.messages import cli, recipient, store, tell_delivery


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers()
    cli.add_tell_parser(subparsers)
    cli.setup_parser(subparsers)
    return parser


@pytest.fixture(autouse=True)
def _no_inherited_session_identity(monkeypatch):
    for name in ("LEMONAID_CHANNEL", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "TMUX_PANE"):
        monkeypatch.delenv(name, raising=False)
    # These tests cover mailbox storage and identity. Recipient state is covered
    # separately, so model successful Codex recipients as having a waiter.
    monkeypatch.setattr(
        tell_delivery.recipient,
        "probe",
        lambda channel, row, mailbox: recipient.State(recipient.LISTENING, "test waiter"),
    )


def _run(parser: argparse.ArgumentParser, *arguments: str) -> None:
    args = parser.parse_args(arguments)
    args.func(args)


def _attach(channel: str, name: str) -> None:
    path = brief_store.briefs_dir() / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {name}\n")
    with db.connect() as conn:
        db.add(conn, channel, "", metadata={})
        attached.attach(conn, channel, path)


def _mailbox(name: str) -> Path:
    with db.connect() as conn:
        lemon_id = identity.ensure(conn, brief_store.briefs_dir() / f"{name}.md")

    return store.mailbox_for_id(lemon_id)


def test_send_and_receive_by_channel_without_tmux(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    parser = _parser()
    monkeypatch.delenv("TMUX_PANE", raising=False)
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:sender")

    _run(parser, "tell", "codex:recipient", "Please review.\nSecond line.")
    sent = capsys.readouterr().out.strip()
    mailbox = _mailbox("recipient")
    assert identity.valid(mailbox.name)
    assert [p.stem for p in mailbox.glob("*.md")] == [sent]

    _run(parser, "mailbox", "receipt", sent)
    assert capsys.readouterr().out == f"{sent} pending\n"

    _run(parser, "mailbox", "next", "--self", "--channel", "codex:recipient")
    output = capsys.readouterr().out
    assert output.startswith("From: claude:sender\nSent: ")
    assert output.endswith("\n\nPlease review.\nSecond line.\n")
    assert not list(mailbox.glob("*.md"))
    assert len(list((mailbox / "done").glob("*.md"))) == 1

    _run(parser, "mailbox", "receipt", sent, "no-such-message")
    delivered, missing = capsys.readouterr().out.splitlines()
    assert delivered.startswith(f"{sent} delivered 20") and missing == "no-such-message unknown"

    with pytest.raises(SystemExit, match="1"):
        _run(parser, "mailbox", "next", "--self", "--channel", "codex:recipient")


def test_brief_name_selects_target_and_self_uses_environment(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("LEMONAID_CHANNEL", "codex:recipient")
    parser = _parser()

    _run(parser, "tell", "recipient", "Hello")
    capsys.readouterr()
    _run(parser, "mailbox", "next", "--self")

    assert "Hello" in capsys.readouterr().out


def test_id_target_and_renamed_brief_keep_the_same_mailbox(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:sender")
    parser = _parser()
    mailbox = _mailbox("recipient")

    _run(parser, "tell", "recipient", "Before rename")
    capsys.readouterr()
    old = brief_store.briefs_dir() / "recipient.md"
    renamed = old.rename(old.with_name("new-name.md"))
    with db.connect() as conn:
        conn.execute(
            "UPDATE session_briefs SET path = ? WHERE channel = ?",
            (str(renamed), "codex:recipient"),
        )
        conn.commit()

    _run(parser, "tell", mailbox.name, "After rename")
    capsys.readouterr()
    assert len(list(mailbox.glob("*.md"))) == 2
    assert not (store.mailbox_root() / "new-name").exists()

    _run(parser, "mailbox", "next", "--self", "--channel", "codex:recipient")
    assert "Before rename" in capsys.readouterr().out
    _run(parser, "mailbox", "next", "--self", "--channel", "codex:recipient")
    assert "After rename" in capsys.readouterr().out


@pytest.mark.parametrize("old_id", ["b0045249ad7b4b9c8dc5bd744f485a18", "hand-made.id 123"])
def test_existing_id_keeps_its_mailbox_and_receives_messages(capsys, old_id):
    _attach("codex:recipient", "recipient")
    brief_path = brief_store.briefs_dir() / "recipient.md"
    brief_path.write_text(f"# recipient\n\nLemon-ID: {old_id}\n")
    parser = _parser()

    _run(parser, "tell", "codex:recipient", "By channel")
    capsys.readouterr()
    _run(parser, "tell", old_id, "By ID")
    capsys.readouterr()

    mailbox = store.mailbox_for_id(old_id)
    assert len(list(mailbox.glob("*.md"))) == 2
    _run(parser, "mailbox", "next", "--self", "--channel", "codex:recipient")
    assert "By channel" in capsys.readouterr().out
    _run(parser, "mailbox", "next", "--self", "--channel", "codex:recipient")
    assert "By ID" in capsys.readouterr().out
    assert len(list((mailbox / "done").glob("*.md"))) == 2


def test_id_path_rejects_traversal_and_symlink(capsys, monkeypatch, tmp_path):
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:sender")
    with pytest.raises(ValueError, match="Invalid lemon ID"):
        store.mailbox_for_id("../escape")
    for invalid in ("", ".hidden", "a" * 256, "SwordOwnPanelHadShaftNagFilmyLap/../"):
        with pytest.raises(ValueError, match="Invalid lemon ID"):
            store.mailbox_for_id(invalid)

    mailbox = _mailbox("recipient")
    outside = tmp_path / "outside"
    outside.mkdir()
    mailbox.parent.mkdir(parents=True)
    mailbox.symlink_to(outside)
    with pytest.raises(SystemExit, match="1"):
        _run(_parser(), "tell", "recipient", "Must stay inside")

    assert "symlink" in capsys.readouterr().err
    assert list(outside.iterdir()) == []


def test_watch_follows_the_id_when_the_brief_filename_changes(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    mailbox = _mailbox("recipient")
    store.send(mailbox, "After rename", "claude:sender")

    def renamed_watch(mailbox_path, still_attached, timeout, find):
        old = brief_store.briefs_dir() / "recipient.md"
        renamed = old.rename(old.with_name("new-name.md"))
        with db.connect() as conn:
            conn.execute(
                "UPDATE session_briefs SET path = ? WHERE channel = ?",
                (str(renamed), "codex:recipient"),
            )
            conn.commit()
        assert still_attached()
        return find(mailbox_path)

    monkeypatch.setattr(store, "watch_next", renamed_watch)
    _run(_parser(), "mailbox", "watch", "--self", "--channel", "codex:recipient")

    assert "After rename" in capsys.readouterr().out


def test_watch_stops_when_the_brief_moves_to_another_channel(capsys, monkeypatch):
    _attach("codex:old", "recipient")
    mailbox = _mailbox("recipient")
    store.send(mailbox, "After reattach", "claude:sender")

    def moved_watch(mailbox_path, still_attached, timeout, find):
        with db.connect() as conn:
            attached.attach(conn, "codex:new", brief_store.briefs_dir() / "recipient.md")
        assert not still_attached()
        raise ValueError("Brief is no longer attached to this lemon")

    monkeypatch.setattr(store, "watch_next", moved_watch)
    with pytest.raises(SystemExit, match="1"):
        _run(_parser(), "mailbox", "watch", "--self", "--channel", "codex:old")

    assert "no longer attached" in capsys.readouterr().err
    assert len(list(mailbox.glob("*.md"))) == 1


def test_direct_id_target_skips_another_invalid_brief(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    _attach("codex:invalid", "invalid")
    mailbox = _mailbox("recipient")
    _mailbox("invalid")
    bad = brief_store.briefs_dir() / "invalid.md"
    bad.write_text(bad.read_text().replace("Brief-ID: ", "Brief-ID: ."))
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:sender")
    warnings = []
    monkeypatch.setattr(lemon._log, "warning", lambda *args: warnings.append(args))

    _run(_parser(), "tell", mailbox.name, "Hello")

    assert len(list(mailbox.glob("*.md"))) == 1
    assert warnings[0][0].startswith("Skipping invalid brief")
    capsys.readouterr()


def test_watch_delivers_one_message_then_exits(tmp_path):
    mailbox = tmp_path / "messages"
    results = []
    thread = threading.Thread(
        target=lambda: results.append(store.watch_next(mailbox, lambda: True, interval=0.01))
    )
    thread.start()
    try:
        time.sleep(0.02)
        store.send(mailbox, "Wake up", "claude:sender")
        thread.join(timeout=2)
        assert not thread.is_alive()
        assert results[0][1].endswith("Wake up\n")
        assert results[0][0].parent == mailbox / "done"
    finally:
        thread.join(timeout=2)


def test_receiving_requires_known_channel_and_attached_brief(capsys, monkeypatch):
    parser = _parser()
    monkeypatch.delenv("LEMONAID_CHANNEL", raising=False)
    with pytest.raises(SystemExit, match="1"):
        _run(parser, "mailbox", "next", "--self")
    assert "Cannot identify this lemon" in capsys.readouterr().err

    with pytest.raises(SystemExit, match="1"):
        _run(parser, "mailbox", "next", "--self", "--channel", "codex:unknown")
    assert "No brief attached" in capsys.readouterr().err


def test_claude_session_id_resolves_self_and_labels_sender(capsys, monkeypatch):
    _attach("claude:12345678", "sender")
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "12345678-long-session-id")
    parser = _parser()

    _run(parser, "tell", "recipient", "Hello")
    assert (
        f"From: {_mailbox('sender').name}" in next(_mailbox("recipient").glob("*.md")).read_text()
    )
    capsys.readouterr()
    store.send(_mailbox("sender"), "Reply", "codex:recipient")
    _run(parser, "mailbox", "next", "--self")

    assert "Reply" in capsys.readouterr().out


def test_codex_thread_id_resolves_self(capsys, monkeypatch):
    _attach("codex:abcdefgh-long-thread-id", "mine")
    monkeypatch.setenv("CODEX_THREAD_ID", "abcdefgh-long-thread-id")
    store.send(_mailbox("mine"), "Hello", "claude:sender")

    _run(_parser(), "mailbox", "next", "--self")

    assert "Hello" in capsys.readouterr().out


def test_explicit_sender_channel_overrides_environment(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:wrong")

    _run(_parser(), "tell", "--channel", "codex:right", "recipient", "Hello")

    assert "From: codex:right" in next(_mailbox("recipient").glob("*.md")).read_text()
    capsys.readouterr()


def test_tell_from_a_plain_shell_uses_the_user_label(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("USER", "sam")

    _run(_parser(), "tell", "recipient", "Hello")

    assert "From: sam" in next(_mailbox("recipient").glob("*.md")).read_text()
    capsys.readouterr()


def test_tell_from_a_tmux_pane_without_a_lemon_uses_the_user_label(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("USER", "sam")
    monkeypatch.setenv("TMUX_PANE", "%9")
    monkeypatch.setattr(self_session, "pane_location", lambda pane: None)

    _run(_parser(), "tell", "recipient", "Hello")

    assert "From: sam" in next(_mailbox("recipient").glob("*.md")).read_text()
    capsys.readouterr()


def test_tmux_fallback_resolves_self_without_harness_id(capsys, monkeypatch):
    _attach("codex:mine", "mine")
    where = self_session.PaneLocation("/dev/ttys7", "work", "4")
    with db.connect() as conn:
        db.add(
            conn,
            "codex:mine",
            "",
            metadata={"tty": where.tty, "tmux_session": where.session, "tmux_window": where.window},
        )
    monkeypatch.setenv("TMUX_PANE", "%7")
    monkeypatch.setattr(self_session, "pane_location", lambda pane: where)
    store.send(_mailbox("mine"), "Hello", "claude:sender")

    _run(_parser(), "mailbox", "next", "--self")

    assert "Hello" in capsys.readouterr().out


def test_tell_reads_stdin(capsys, monkeypatch):
    _attach("codex:recipient", "recipient")
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:sender")
    monkeypatch.setattr(sys, "stdin", io.StringIO("- bullet\nsecond line\n"))

    _run(_parser(), "tell", "recipient", "-")

    assert (
        next(_mailbox("recipient").glob("*.md")).read_text().endswith("\n\n- bullet\nsecond line\n")
    )
    capsys.readouterr()


def test_failed_print_restores_message(monkeypatch):
    _attach("codex:mine", "mine")
    monkeypatch.setenv("LEMONAID_CHANNEL", "codex:mine")
    mailbox = _mailbox("mine")
    store.send(mailbox, "Keep me", "claude:sender")

    class BrokenOutput:
        def write(self, text):
            raise BrokenPipeError("closed")

    monkeypatch.setattr(sys, "stdout", BrokenOutput())
    with pytest.raises(BrokenPipeError):
        _run(_parser(), "mailbox", "next", "--self")

    assert len(list(mailbox.glob("*.md"))) == 1
    assert not list((mailbox / "done").glob("*.md"))


def test_failed_read_restores_message(tmp_path, monkeypatch):
    mailbox = tmp_path / "messages"
    store.send(mailbox, "Keep me", "claude:sender")
    read_text = type(mailbox).read_text

    def unreadable(path, *args, **kwargs):
        if path.parent.name == "done":
            raise OSError("unreadable")

        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(type(mailbox), "read_text", unreadable)
    with pytest.raises(OSError, match="unreadable"):
        store.take_next(mailbox)

    assert len(list(mailbox.glob("*.md"))) == 1
    assert not list((mailbox / "done").glob("*.md"))


def test_watch_stops_when_attachment_moves_or_timeout(tmp_path):
    mailbox = tmp_path / "messages"
    with pytest.raises(ValueError, match="no longer attached"):
        store.watch_next(mailbox, lambda: False, interval=0.01)

    with pytest.raises(TimeoutError, match="timeout"):
        store.watch_next(mailbox, lambda: True, timeout=0.01, interval=0.01)


def test_watch_beside_an_armed_watcher_is_a_no_op(capsys, monkeypatch):
    _attach("claude:recipient", "recipient")
    monkeypatch.setattr(cli.wait_state, "is_armed", lambda lemon_id, grace=0: True)
    monkeypatch.setattr(cli.push_scout, "running", lambda lemon_id, session_id="": True)
    monkeypatch.setattr(
        store, "watch_next", lambda *args, **kwargs: pytest.fail("started a second watcher")
    )

    _run(_parser(), "mailbox", "watch", "--self", "--channel", "claude:recipient")

    assert "push scout running; " in capsys.readouterr().out


def test_next_beside_an_armed_watcher_still_takes_a_message(capsys, monkeypatch):
    _attach("claude:recipient", "recipient")
    store.send(_mailbox("recipient"), "Waiting for you", "claude:sender")
    monkeypatch.setattr(cli.wait_state, "is_armed", lambda lemon_id, grace=0: True)

    _run(_parser(), "mailbox", "next", "--self", "--channel", "claude:recipient")

    assert "Waiting for you" in capsys.readouterr().out


def test_tell_writes_id_before_warning_when_piped(tmp_path):
    env = {**os.environ, "LEMONAID_HOME": str(tmp_path)}
    code = (
        "import sys; from unittest import mock; from lemonaid.messages import cli;"
        "d = mock.Mock(line='WARNING', will_read=True, message='m');"
        "cli.receipts.message_id = lambda m: 'ID';"
        "cli._report(d, 's', 'l')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    assert result.stdout.splitlines() == ["ID", "WARNING"]
