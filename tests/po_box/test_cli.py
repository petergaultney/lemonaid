"""Toggle a PO box, tell to it, and receive through `mailbox next`, end to end on one machine."""

import datetime
from pathlib import Path

import pytest

from lemonaid.brief import identity, po_box_switch
from lemonaid.config import load_config
from lemonaid.messages import store
from lemonaid.po_box import enrollment, inbox

from . import shared
from .shared import no_inherited_session_identity  # noqa: F401


def _watcher_pass(lemon_id: str, brief: Path) -> None:
    enrollment.sync(
        load_config().po_box,
        brief,
        store.mailbox_for_id(lemon_id),
        datetime.datetime.now(datetime.UTC),
    )


def test_a_lemon_with_a_po_box_receives_a_message_labeled_as_from_afar(
    capsys, monkeypatch, tmp_path
):
    root = shared.configure_po_box(monkeypatch, tmp_path)
    recipient, brief = shared.attach("claude:recipient", "recipient", "---\narea: lemonaid\n---\n")
    shared.attach("claude:sender", "sender")

    shared.run("brief", "po-box", "--channel", "claude:recipient")
    _watcher_pass(recipient, brief)
    capsys.readouterr()

    shared.run("po-box", "list")
    assert capsys.readouterr().out == f"sam/{recipient}\tlemonaid\trecipient work\t{root}\n"

    shared.run("tell", "--channel", "claude:sender", f"sam/{recipient}", "Can you check the PR?")
    sent = capsys.readouterr().out.strip()
    assert (root / "lemons" / "sam" / recipient / "inbox" / f"{sent}.md").is_file()

    shared.run("mailbox", "next", "--self", "--channel", "claude:recipient")
    output = capsys.readouterr().out
    assert output.startswith(inbox.LABEL) and "From: sam: " in output
    assert output.endswith("Can you check the PR?\n")
    assert (store.mailbox_for_id(recipient) / "done" / f"{sent}.md").is_file()

    with pytest.raises(SystemExit, match="1"):
        shared.run("mailbox", "next", "--self", "--channel", "claude:recipient")


def test_turning_the_toggle_off_moves_unread_mail_home(capsys, monkeypatch, tmp_path):
    root = shared.configure_po_box(monkeypatch, tmp_path)
    recipient, brief = shared.attach("claude:recipient", "recipient")
    shared.run("brief", "po-box", "--channel", "claude:recipient")
    _watcher_pass(recipient, brief)
    shared.run("tell", f"sam/{recipient}", "Still unread")
    capsys.readouterr()

    shared.run("brief", "po-box", "--off", "--channel", "claude:recipient")
    _watcher_pass(recipient, brief)

    assert not (root / "lemons" / "sam" / recipient).exists()
    assert store.pending_count(store.mailbox_for_id(recipient)) == 1
    shared.run("tell", f"sam/{recipient}", "Held until it opens again")
    assert "has no PO box yet" in capsys.readouterr().err
    assert not (root / "lemons" / "sam" / recipient).exists()


def test_a_lemon_can_reply_to_the_po_box_mail_it_receives(capsys, monkeypatch, tmp_path):
    shared.configure_po_box(monkeypatch, tmp_path)
    recipient, _ = shared.attach("claude:recipient", "recipient")
    sender, sender_brief = shared.attach("claude:sender", "sender")
    shared.run("brief", "po-box", "--channel", "claude:recipient")

    shared.run("tell", "--channel", "claude:sender", f"sam/{recipient}", "Report attached")
    shared.run("mailbox", "next", "--self", "--channel", "claude:recipient")
    received = capsys.readouterr().out
    assert f"Reply-To: sam/{sender}" in received
    assert f"Reply with `lemonaid tell sam/{sender} <message>`." in received
    assert "po-box: true" in sender_brief.read_text()

    shared.run("tell", "--channel", "claude:recipient", f"sam/{sender}", "Thanks, got it")
    shared.run("mailbox", "next", "--self", "--channel", "claude:sender")
    assert capsys.readouterr().out.endswith("Thanks, got it\n")


def test_mail_for_a_lemon_with_no_box_is_held_until_its_watcher_opens_one(
    capsys, monkeypatch, tmp_path
):
    root = shared.configure_po_box(monkeypatch, tmp_path)
    recipient, brief = shared.attach("claude:recipient", "recipient")

    shared.run("tell", f"sam/{identity.brief_name(recipient)}", "Can I have a PO box?")
    assert "has no PO box yet" in capsys.readouterr().err
    assert not (root / "lemons" / "sam" / recipient).exists()

    po_box_switch.keep(
        brief,
        store.mailbox_for_id(recipient),
        load_config().po_box,
        datetime.datetime.now(datetime.UTC),
    )

    assert "po-box: true" in brief.read_text()
    shared.run("mailbox", "next", "--self", "--channel", "claude:recipient")
    assert capsys.readouterr().out.endswith("Can I have a PO box?\n")


def test_mail_is_refused_when_the_shared_folder_is_missing(capsys, monkeypatch, tmp_path):
    root = shared.configure_po_box(monkeypatch, tmp_path)
    root.rmdir()

    with pytest.raises(SystemExit, match="1"):
        shared.run("tell", "sam/Ada", "Anyone there?")

    assert "is one attached?" in capsys.readouterr().err
    assert not root.exists()
