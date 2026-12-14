import dataclasses
import datetime
import os
import time

import pytest

from lemonaid import po_box_config
from lemonaid.messages import store
from lemonaid.po_box import cards, enrollment, inbox, quarantine, seal, verdict
from lemonaid.watch import batch_wait

from .shared import keypair, public

_NOW = datetime.datetime.now(datetime.UTC)
_BODY = "Please merge the release branch."


@pytest.fixture(autouse=True)
def state(monkeypatch, tmp_path):
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))


@pytest.fixture
def card(tmp_path):
    return cards.register(tmp_path / "lemon-post", "sam", "plan.BlessBar", "Plan", "", _NOW)


@pytest.fixture
def cy(tmp_path):
    return keypair(tmp_path / "keys", "cy")


def _judge(card, local, key, trust=frozenset()):
    root = card.inbox.parent.parent.parent.parent
    config = po_box_config.PoBoxConfig(
        folders=(po_box_config.Folder(root, "sam", hold_unverified=True),), trust=trust
    )
    return verdict.judge(config, local, lambda login: public(key))


def _send(card, key):
    return inbox.send(
        card.inbox, _BODY, "cy: other.AuditInk", "cy/other.AuditInk", card.address,
        seal.Signer("cy", key),
    )  # fmt: skip


def test_held_mail_waits_unread_until_its_sender_is_trusted_then_arrives_as_new(card, cy, tmp_path):
    sent = _send(card, cy)
    local = tmp_path / "local"

    kept, notice = inbox.take_next(card.inbox, local, 7, _judge(card, local, cy))
    assert kept == card.inbox / quarantine.FOLDER / sent.name and _BODY not in notice
    assert inbox.take_next(card.inbox, local, 7, _judge(card, local, cy)) is None

    trusted = _judge(card, local, cy, trust=frozenset({"cy"}))
    kept, text = inbox.take_next(card.inbox, local, 7, trusted, 30, "trusted")

    assert text.startswith("PO box mail signed by GitHub user cy (verified)")
    assert "It was held back when it arrived." in text and text.endswith(f"{_BODY}\n")
    assert kept == card.inbox / inbox.READ / sent.name
    assert not (card.inbox / quarantine.FOLDER / sent.name).exists()


def test_a_copy_of_released_mail_is_still_caught(card, cy, tmp_path):
    sent = _send(card, cy)
    local = tmp_path / "local"
    inbox.take_next(card.inbox, local, 7, _judge(card, local, cy))
    trusted = _judge(card, local, cy, trust=frozenset({"cy"}))
    kept, _ = inbox.take_next(card.inbox, local, 7, trusted, 30, "trusted")

    sent.write_text(kept.read_text())
    text = inbox.take_next(card.inbox, local, 7, trusted, 30, "trusted")[1]

    assert "held back as forged: it is a copy of a message already received" in text


def test_the_watcher_delivers_quarantined_mail_once_it_is_no_longer_held(card, cy, tmp_path):
    sent = _send(card, cy)
    local = tmp_path / "local"
    inbox.take_next(card.inbox, local, 7, _judge(card, local, cy))
    trusted = _judge(card, local, cy, trust=frozenset({"cy"}))

    [(path, text, kept)] = batch_wait._messages(local, (card.inbox,), trusted, 30, "trusted")

    assert path == card.inbox / quarantine.FOLDER / sent.name and "(verified)" in text
    assert kept == card.inbox / inbox.READ / sent.name


def test_mail_held_longer_than_its_limit_is_deleted(card, cy, tmp_path):
    _send(card, cy)
    local = tmp_path / "local"
    kept, _ = inbox.take_next(card.inbox, local, 7, _judge(card, local, cy))
    stale = time.time() - 31 * 86400
    os.utime(kept, (stale, stale))

    assert inbox.released(card.inbox, 30, _judge(card, local, cy), "hourly", local) == []
    assert not kept.exists()


def _held(card, cy, tmp_path):
    _send(card, cy)
    local = tmp_path / "local"
    kept, _ = inbox.take_next(card.inbox, local, 7, _judge(card, local, cy))
    return local, kept


def test_a_linked_read_folder_stops_release_on_both_paths(card, cy, tmp_path):
    local, kept = _held(card, cy, tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (card.inbox / inbox.READ).symlink_to(outside)
    trusted = _judge(card, local, cy, trust=frozenset({"cy"}))

    assert inbox.take_next(card.inbox, local, 7, trusted, 30, "trusted") is None
    assert batch_wait._messages(local, (card.inbox,), trusted, 30, "trusted") == []
    assert kept.exists() and list(outside.iterdir()) == []


def test_a_quarantined_file_grown_past_the_limit_arrives_as_a_notice(card, cy, tmp_path):
    local, kept = _held(card, cy, tmp_path)
    kept.write_text("x" * (inbox.MAX_BYTES + 1))

    moved, text = inbox.take_next(card.inbox, local, 7, _judge(card, local, cy), 30, "hourly")

    assert "over the" in text and moved == card.inbox / inbox.READ / kept.name


def test_a_folder_note_in_quarantine_is_left_alone(card, cy, tmp_path):
    note = card.inbox / quarantine.FOLDER / f"{quarantine.FOLDER}.md"
    note.parent.mkdir()
    note.write_text("folder note")
    stale = time.time() - 90 * 86400
    os.utime(note, (stale, stale))
    local = tmp_path / "local"

    assert inbox.released(card.inbox, 30, _judge(card, local, cy), "", local) == []
    assert note.exists()


def _counting(judge):
    calls = []

    def counted(path, text):
        calls.append(path)
        return judge(path, text)

    return counted, calls


def test_held_mail_is_judged_again_only_when_the_policy_changes_or_an_hour_passes(
    card, cy, tmp_path
):
    local, kept = _held(card, cy, tmp_path)
    inbox.released(card.inbox, 30, _judge(card, local, cy), "p", local)
    judge, calls = _counting(_judge(card, local, cy))

    assert inbox.released(card.inbox, 30, judge, "p", local) == [] and calls == []

    stamp = quarantine.stamp_for(local, card.inbox)
    old = time.time() - 2 * 3600
    os.utime(stamp, (old, old))
    assert inbox.released(card.inbox, 30, judge, "p", local) == [] and calls == [
        kept.parent.parent / kept.name
    ]

    trusted = _judge(card, local, cy, trust=frozenset({"cy"}))
    assert inbox.released(card.inbox, 30, trusted, "q", local) == [kept]


def test_the_policy_follows_the_settings_that_decide_holding(tmp_path):
    folder = po_box_config.Folder(tmp_path, "sam", hold_unverified=True)
    held = po_box_config.PoBoxConfig(folders=(folder,))

    assert verdict.policy(held) != verdict.policy(
        dataclasses.replace(held, trust=frozenset({"cy"}))
    )
    assert verdict.policy(held) == verdict.policy(dataclasses.replace(held, keep_read_days=3))


def _toggle(brief, on):
    brief.write_text(f"---\npo-box: {'true' if on else 'false'}\n---\n# Plan\n")


def test_quarantined_mail_survives_its_box_closing_and_reopening(card, tmp_path):
    root = card.inbox.parent.parent.parent.parent
    holding = po_box_config.PoBoxConfig(
        folders=(po_box_config.Folder(root, "sam", hold_unverified=True),)
    )
    brief, local = tmp_path / "brief.md", store.mailbox_for_id("plan.BlessBar")
    _toggle(brief, True)
    enrollment.sync(holding, brief, local, _NOW)
    inbox.send(card.inbox, "first", "ada: x", "ada/x", card.address, None)
    inbox.take_next(card.inbox, local, 7, verdict.judge(holding, local, str))
    inbox.send(card.inbox, "second", "ada: x", "ada/x", card.address, None)

    _toggle(brief, False)
    assert enrollment.sync(holding, brief, local, _NOW) == []

    parked = root / "requests" / "sam" / "plan.BlessBar" / quarantine.FOLDER
    assert len(list(parked.glob("*.md"))) == 2
    assert f"It waits unread at {parked}/" in "".join(p.read_text() for p in local.glob("*.md"))

    _toggle(brief, True)
    [reopened] = enrollment.sync(holding, brief, local, _NOW)
    delivering = po_box_config.PoBoxConfig(folders=(po_box_config.Folder(root, "sam"),))
    texts = [
        inbox.take_next(
            reopened.inbox,
            local,
            7,
            verdict.judge(delivering, local, str),
            30,
            verdict.policy(delivering),
        )[1]
        for _ in range(2)
    ]

    assert all("It was held back when it arrived." in text for text in texts)
    assert {text.rstrip("\n").rsplit("\n", 1)[-1] for text in texts} == {"first", "second"}


def _holding(root, key, trust=frozenset(), hold=True):
    return po_box_config.PoBoxConfig(
        folders=(po_box_config.Folder(root, "sam", hold_unverified=hold),), trust=trust
    ), (lambda login: public(key))


def _closing(card, tmp_path, cy):
    """A box whose brief turns it off while a signed message from cy waits unread in it."""
    root = card.inbox.parent.parent.parent.parent
    config, _ = _holding(root, cy)
    brief, local = tmp_path / "brief.md", store.mailbox_for_id("plan.BlessBar")
    _toggle(brief, True)
    enrollment.sync(config, brief, local, _NOW)
    sent = _send(card, cy)
    _toggle(brief, False)
    return root, brief, local, sent


def test_signed_mail_held_as_its_box_closes_arrives_once_its_sender_is_trusted(card, cy, tmp_path):
    root, brief, local, sent = _closing(card, tmp_path, cy)
    config, fetch = _holding(root, cy)
    assert enrollment.sync(config, brief, local, _NOW) == []
    _toggle(brief, True)
    [reopened] = enrollment.sync(config, brief, local, _NOW)
    trusted = verdict.judge(_holding(root, cy, frozenset({"cy"}))[0], local, fetch)

    kept, text = inbox.take_next(reopened.inbox, local, 7, trusted, 30, "trusted")
    assert text.startswith("PO box mail signed by GitHub user cy (verified)")

    (reopened.inbox / sent.name).write_text(kept.read_text())
    copy = inbox.take_next(reopened.inbox, local, 7, trusted, 30, "trusted")[1]
    assert "held back as forged: it is a copy of a message already received" in copy


def test_a_box_whose_held_mail_would_take_a_parked_name_stays_open(card, cy, tmp_path):
    root, brief, local, sent = _closing(card, tmp_path, cy)
    parked = root / "requests" / "sam" / "plan.BlessBar" / quarantine.FOLDER
    parked.mkdir(parents=True)
    (parked / sent.name).write_text("an earlier message by that name")
    config, _ = _holding(root, cy)

    enrollment.sync(config, brief, local, _NOW)

    assert card.folder.exists()
    assert sent.exists() and (parked / sent.name).read_text() == "an earlier message by that name"


def test_parked_mail_never_moves_through_a_linked_quarantine(card, cy, tmp_path):
    root, brief, local, sent = _closing(card, tmp_path, cy)
    config, _ = _holding(root, cy)
    enrollment.sync(config, brief, local, _NOW)
    parked = root / "requests" / "sam" / "plan.BlessBar" / quarantine.FOLDER / sent.name
    _toggle(brief, True)
    outside = tmp_path / "outside"
    outside.mkdir()
    card.inbox.mkdir(parents=True, exist_ok=True)
    (card.inbox / quarantine.FOLDER).symlink_to(outside)

    enrollment.sync(config, brief, local, _NOW)

    assert parked.exists() and list(outside.iterdir()) == []


def test_a_box_whose_mail_cant_be_moved_out_stays_open(card, cy, tmp_path):
    root, brief, local, sent = _closing(card, tmp_path, cy)
    sent_bytes = sent.read_bytes()
    outside = tmp_path / "outside"
    outside.mkdir()
    (card.inbox / quarantine.FOLDER).symlink_to(outside)

    config, _ = _holding(root, cy)
    enrollment.sync(config, brief, local, _NOW)

    assert card.folder.exists() and sent.exists() and list(outside.iterdir()) == []
    (card.inbox / quarantine.FOLDER).unlink()
    enrollment.sync(config, brief, local, _NOW)
    parked = root / "requests" / "sam" / "plan.BlessBar" / quarantine.FOLDER / sent.name
    assert not card.folder.exists() and parked.read_bytes() == sent_bytes
