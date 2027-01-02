"""Toggle a PO box, tell to it, and receive through `mailbox next`, end to end on one machine."""

import argparse
import datetime
import time
import types
from pathlib import Path

import pytest

from lemonaid import po_box, po_box_config
from lemonaid.brief import archive, identity, po_box_switch
from lemonaid.config import load_config
from lemonaid.inbox import db
from lemonaid.messages import store
from lemonaid.po_box import cards, enrollment, inbox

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


def test_listing_without_the_configured_folder_says_po_boxes_are_not_set_up(
    capsys, monkeypatch, tmp_path
):
    shared.configure_po_box(monkeypatch, tmp_path).rmdir()

    with pytest.raises(SystemExit, match="1"):
        shared.run("po-box", "list")
    assert "aren't set up" in capsys.readouterr().err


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


def _card_elsewhere(root: Path, owner: str, lemon_id: str) -> cards.Card:
    return cards.register(
        root, owner, lemon_id, "remote work", "lemonaid", datetime.datetime.now(datetime.UTC)
    )


def test_a_lemon_named_by_no_lemon_here_gets_the_message_in_its_po_box(
    capsys, monkeypatch, tmp_path
):
    root = shared.configure_po_box(monkeypatch, tmp_path)
    card = _card_elsewhere(root, "ada", "Pepper.fix-the-sink")
    shared.attach("claude:sender", "sender")

    shared.run("tell", "--channel", "claude:sender", "Pepper", "Done with the brief")

    sent = capsys.readouterr()
    assert "sending to ada/Pepper.fix-the-sink" in sent.err
    assert (card.inbox / f"{sent.out.strip()}.md").is_file()


def test_several_po_boxes_by_one_name_are_listed_instead_of_sent_to(capsys, monkeypatch, tmp_path):
    root = shared.configure_po_box(monkeypatch, tmp_path)
    first = _card_elsewhere(root, "ada", "Pepper.one-thing")
    second = _card_elsewhere(root, "kim", "Pepper.another")

    with pytest.raises(SystemExit, match="1"):
        shared.run("tell", "Pepper", "Which one?")

    err = capsys.readouterr().err
    assert first.address in err and second.address in err
    assert not any(first.inbox.iterdir()) and not any(second.inbox.iterdir())


def test_a_name_no_lemon_or_po_box_has_says_how_to_reach_another_machine(
    capsys, monkeypatch, tmp_path
):
    shared.configure_po_box(monkeypatch, tmp_path)

    with pytest.raises(SystemExit, match="1"):
        shared.run("tell", "Nobody", "Hello?")

    err = capsys.readouterr().err
    assert "found 0" in err and "lemonaid po-box list" in err


def _archive(channel: str, path: Path) -> None:
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
        assert row is not None
        db.archive(conn, row.id, "place-teardown")
        archive.archive(conn, path, time.time(), {channel}, why="test")


def test_a_name_two_archived_lemons_here_share_never_goes_to_a_po_box(
    capsys, monkeypatch, tmp_path
):
    root = shared.configure_po_box(monkeypatch, tmp_path)
    card = _card_elsewhere(root, "ada", "Pepper.fix-the-sink")
    for each in ("one", "two"):
        _, path = shared.attach(f"claude:{each}", each, f"---\nbrief-id: Pepper.{each}\n---\n")
        _archive(f"claude:{each}", path)

    with pytest.raises(SystemExit, match="1"):
        shared.run("tell", "Pepper", "Which one?")

    assert not any(card.inbox.iterdir())
    assert not (root / "requests").exists()


def test_a_box_that_closes_before_sending_gets_nothing_held_for_it(tmp_path):
    root = tmp_path / "lemon-post"
    card = _card_elsewhere(root, "ada", "Pepper.fix-the-sink")
    cards.remove(card)

    with pytest.raises(SystemExit, match="1"):
        po_box.tell.send_to_box(
            po_box_config.Folder(root, "sam"), card, "Still there?", "sender", lambda _: "", None
        )

    assert not (root / "requests").exists()


def test_an_address_unsafe_as_a_folder_is_refused_in_one_line(capsys, monkeypatch, tmp_path):
    shared.configure_po_box(monkeypatch, tmp_path)

    with pytest.raises(SystemExit, match="1"):
        shared.run("tell", "./Pepper", "Hello?")

    assert "Not safe as a PO box folder name" in capsys.readouterr().err


def test_po_box_keys_refetches_everyone_trusted_now_and_keeps_the_cache_on_failure(
    capsys, monkeypatch, tmp_path
):
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))
    cached = tmp_path / "state" / "po-box" / "github-keys"
    cached.mkdir(parents=True)
    (cached / "ada.keys").write_text("ssh-ed25519 AAAAold\n")
    (cached / "bob.keys").write_text("ssh-ed25519 AAAAbob\n")
    config = po_box_config.PoBoxConfig(trust=frozenset({"ada", "bob"}))
    monkeypatch.setattr(po_box.cli, "load_config", lambda: types.SimpleNamespace(po_box=config))

    def fetch(login: str) -> str:
        if login == "bob":
            raise OSError("offline")
        return "ssh-ed25519 AAAAnew\n"

    monkeypatch.setattr(po_box.github_keys, "from_github", fetch)

    with pytest.raises(SystemExit):
        po_box.cli.cmd_keys(argparse.Namespace(login=[], accept=False))

    out = capsys.readouterr()
    assert out.out == "ada: 1 key\n" and "bob: not refetched (offline)" in out.err
    assert (cached / "ada.keys").read_text() == "ssh-ed25519 AAAAnew\n"
    assert (cached / "bob.keys").read_text() == "ssh-ed25519 AAAAbob\n"


def test_po_box_keys_refuses_a_login_that_isnt_trusted(capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))
    config = po_box_config.PoBoxConfig(trust=frozenset({"ada"}))
    monkeypatch.setattr(po_box.cli, "load_config", lambda: types.SimpleNamespace(po_box=config))
    monkeypatch.setattr(po_box.github_keys, "from_github", pytest.fail)

    with pytest.raises(SystemExit):
        po_box.cli.cmd_keys(argparse.Namespace(login=["../etc", "ada"], accept=False))

    assert "Not trusted, so never fetched: ../etc" in capsys.readouterr().err
    assert not (tmp_path / "state").exists()


def test_po_box_keys_counts_keys_waiting_for_acceptance_and_accept_pins_them(
    capsys, monkeypatch, tmp_path
):
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))
    config = po_box_config.PoBoxConfig(trust=frozenset({"ada"}), pin_keys=True)
    monkeypatch.setattr(po_box.cli, "load_config", lambda: types.SimpleNamespace(po_box=config))
    monkeypatch.setattr(
        po_box.github_keys,
        "from_github",
        lambda login: "ssh-ed25519 AAAAold\nssh-ed25519 AAAAnew\n",
    )
    po_box.key_pins.pin("ada", ["ssh-ed25519 AAAAold"], po_box.key_pins.pins_dir())

    po_box.cli.cmd_keys(argparse.Namespace(login=[], accept=False))
    po_box.cli.cmd_keys(argparse.Namespace(login=["ada"], accept=True))

    assert (
        capsys.readouterr().out
        == "ada: 2 keys, 1 not accepted (--accept accepts them)\nada: 2 keys\n"
    )
