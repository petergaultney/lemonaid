"""Keep a lemon's PO box card in step with the `PO box: yes` toggle in its brief.

The watcher calls `sync` on each pass. Turning the toggle on registers the lemon in every
attached shared folder, and its cards are renewed while the watcher runs; mail held for it
while it had no box moves in. Turning it off, or the brief reaching `done`, removes the
cards and moves unread mail to the local mailbox.
"""

import datetime
from pathlib import Path

from .. import po_box_config
from ..brief import flags, frontmatter, status
from ..log import get_logger
from ..messages import store
from . import cards, github_keys, inbox, requests, verdict

_log = get_logger("po_box.enrollment")

LABEL = "PO box"


def _close(root: Path, card: cards.Card, local_mailbox: Path, judge: verdict.Judge) -> None:
    local_mailbox.mkdir(parents=True, exist_ok=True)
    with store.receive_lock(local_mailbox, wait=False) as held:
        if not held:
            return  # a receiver is reading the box; the next pass closes it

        try:
            parked_in = requests.parked(root, card)
            moved = inbox.unread_to_local(card.inbox, local_mailbox, judge, parked_in)
            requests.park(card, parked_in)
        except (ValueError, OSError) as error:
            _log.warning(
                "can't keep %s's quarantined mail; leaving the box open: %s", card.address, error
            )
            return

        cards.remove(card)
    _log.info("closed %s's PO box, moving %d unread message(s) home", card.address, moved)


def _with_held_mail(root: Path, card: cards.Card) -> cards.Card:
    try:
        requests.deliver(root, card)
    except OSError as error:
        _log.warning("can't move held mail into %s's PO box: %s", card.address, error)
    return card


def _sync_one(
    folder: po_box_config.Folder,
    wanted: tuple[str, str] | None,
    local_mailbox: Path,
    now: datetime.datetime,
    judge: verdict.Judge,
) -> cards.Card | None:
    card = cards.registered(folder.root, folder.owner, local_mailbox.name)
    if wanted is None:
        if card is not None:
            _close(folder.root, card, local_mailbox, judge)
        return None

    title, area = wanted
    if card is not None and (card.title, card.area) == (title, area):
        try:
            card = cards.renew_if_due(card, now)
        except OSError as error:
            _log.warning("can't renew %s's PO box in %s: %s", card.address, folder.root, error)
        return _with_held_mail(folder.root, card)

    try:
        written = cards.register(folder.root, folder.owner, local_mailbox.name, title, area, now)
    except (ValueError, OSError) as error:
        _log.warning("can't open a PO box for %s in %s: %s", local_mailbox.name, folder.root, error)
        return None

    if card is None:
        _log.info("opened a PO box for %s in %s", written.address, folder.root)
    return _with_held_mail(folder.root, written)


def sync(
    config: po_box_config.PoBoxConfig, brief: Path, local_mailbox: Path, now: datetime.datetime
) -> list[cards.Card]:
    """The lemon's live cards, one per attached folder, after matching them to *brief*."""
    folders = po_box_config.attached(config)
    if not folders:
        return []

    try:
        text = brief.read_text(encoding="utf-8")
        frontmatter.fields(text)
    except (OSError, UnicodeError, ValueError) as error:
        _log.warning(
            "can't read %s for its PO box toggle; leaving the box as it is: %s", brief, error
        )
        return [
            card
            for folder in folders
            if (card := cards.registered(folder.root, folder.owner, local_mailbox.name))
        ]

    judge = verdict.judge(config, local_mailbox, github_keys.from_github)
    parts = status.split(text)
    wanted = (
        (parts.title, parts.area.strip())
        if flags.is_on(text, LABEL) and parts.status != "done"
        else None
    )
    return [
        card
        for folder in folders
        if (card := _sync_one(folder, wanted, local_mailbox, now, judge)) is not None
    ]
