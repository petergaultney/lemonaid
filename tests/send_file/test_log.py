"""A lemon's `send-file` sends are kept, recorded, and shown in its conversation."""

import argparse
import contextlib

from lemonaid.conversation import entry
from lemonaid.send_file import cli, log
from lemonaid.stand import attachments, sent_attachments


def _kept(tmp_path, name="a.png"):
    source = tmp_path / name
    source.write_bytes(b"png")
    kept = attachments.keep(source)
    assert not isinstance(kept, str)
    return kept


def test_a_sent_file_is_copied_and_shown_among_the_messages_by_time(tmp_path):
    kept = _kept(tmp_path)
    log.record("codex:1", "the chart", [kept])
    (tmp_path / "a.png").write_bytes(b"changed")
    said = [
        entry.Entry(entry.LEMON, "first", "2000-01-01T00:00:00Z"),
        entry.Entry(entry.LEMON, "after", "2999-01-01T00:00:00Z"),
    ]

    merged = log.merged("codex:1", said)
    shown, found = sent_attachments.of("codex:1", merged)

    assert [each.text for each in merged] == ["first", "the chart", "after"]
    assert shown[1]["files"] == [("a.png", 3, kept.id)]
    assert found == [kept.id]
    assert kept.path.read_bytes() == b"png"


def test_sends_before_the_conversation_read_began_and_other_lemons_sends_are_left_out(tmp_path):
    log.record("codex:1", "old", [_kept(tmp_path)])
    said = [entry.Entry(entry.LEMON, "now", "2999-01-01T00:00:00Z")]

    assert log.merged("codex:1", said) == said
    assert log.merged("codex:2", said) == said


def test_the_command_refuses_a_file_it_cannot_keep(tmp_path, capsys):
    args = argparse.Namespace(files=[str(tmp_path / "missing.png")], caption="", channel="codex:1")

    try:
        cli.cmd_send_file(args)
    except SystemExit as stop:
        assert stop.code == 1

    assert "is not a file" in capsys.readouterr().err
    assert log.mark("codex:1") == ""


def test_the_command_records_the_files_for_the_lemon_named(tmp_path, capsys):
    source = tmp_path / "b.txt"
    source.write_text("hi")

    cli.cmd_send_file(argparse.Namespace(files=[str(source)], caption="notes", channel="codex:9"))

    [sent] = log.merged("codex:9", [])
    assert (sent.text, sent.files[0][0]) == ("notes", "b.txt")
    assert "sent 1 file" in capsys.readouterr().out


def _attachment_folders():
    return sorted(attachments._root().iterdir()) if attachments._root().is_dir() else []


def test_a_batch_with_a_missing_file_keeps_none_of_its_copies_and_loses_no_earlier_send(tmp_path):
    first = tmp_path / "ok.txt"
    first.write_text("hi")
    cli.cmd_send_file(argparse.Namespace(files=[str(first)], caption="one", channel="codex:3"))
    before = _attachment_folders()

    with contextlib.suppress(SystemExit):
        cli.cmd_send_file(
            argparse.Namespace(
                files=[str(first), str(tmp_path / "missing.txt")], caption="", channel="codex:3"
            )
        )

    assert _attachment_folders() == before
    assert [each.text for each in log.merged("codex:3", [])] == ["one"]
