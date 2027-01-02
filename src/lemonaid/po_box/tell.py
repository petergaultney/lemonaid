"""`tell owner/lemon`: send a message to the PO box of a lemon on someone else's machine."""

import datetime
import sys
from collections import abc

from .. import po_box_config
from ..brief import identity
from ..messages import receipts
from . import cards, inbox, requests, seal, sshsig


def is_address(target: str) -> bool:
    return "/" in target


def _holding(
    folders: list[po_box_config.Folder], target: str, now: datetime.datetime
) -> po_box_config.Folder:
    """Where to hold mail for a lemon with no box: the first folder its owner has a live box in."""
    owner = target.partition("/")[0]
    return next(
        (
            f
            for f in folders
            if any(c.owner == owner and not c.expired(now) for c in cards.everyone(f.root))
        ),
        folders[0],
    )


def _route(
    folders: list[po_box_config.Folder], target: str, now: datetime.datetime
) -> tuple[po_box_config.Folder, cards.Card | None]:
    """The first folder in config order with a live card at *target*, or where to hold its mail.

    Raises LookupError, naming the first folder's reason, when the lemon has a card somewhere
    but none is live.
    """
    problems: list[LookupError] = []
    for folder in folders:
        try:
            return folder, cards.find(folder.root, target, now)
        except cards.NoBox:
            continue
        except LookupError as problem:
            problems.append(problem)

    if problems:
        raise problems[0]

    return _holding(folders, target, now), None


ReplyFor = abc.Callable[[po_box_config.Folder], str]


def boxes_named(
    folders: abc.Iterable[po_box_config.Folder], name: str, now: datetime.datetime
) -> list[tuple[po_box_config.Folder, cards.Card]]:
    """The live PO boxes whose Lemon-ID, or its name half, is *name*, one per address."""
    found: dict[str, tuple[po_box_config.Folder, cards.Card]] = {}
    for folder in folders:
        for card in cards.everyone(folder.root):
            if not card.expired(now) and name in (
                card.lemon_id,
                identity.brief_name(card.lemon_id),
            ):
                found.setdefault(card.address, (folder, card))
    return list(found.values())


def _attached(config: po_box_config.PoBoxConfig) -> list[po_box_config.Folder]:
    if not config.folders:
        print("PO boxes aren't set up: set [po-box] root and owner in config.toml", file=sys.stderr)
        raise SystemExit(1)

    folders = po_box_config.attached(config)
    if not folders:
        roots = ", ".join(str(f.root) for f in config.folders)
        print(
            po_box_config.outside_sandbox(config)
            or f"No PO box folder is there ({roots}); is one attached?",
            file=sys.stderr,
        )
        raise SystemExit(1)

    return folders


def _deliver(
    folder: po_box_config.Folder,
    card: cards.Card | None,
    target: str,
    body: str,
    sender: str,
    reply_for: ReplyFor,
    by: seal.Signer | None,
) -> None:
    """Prints the message ID, or exits 1 with the reason it wasn't sent."""
    try:
        sender, reply_to = f"{folder.owner}: {sender}", reply_for(folder)
        if card is not None:
            path = inbox.send(card.inbox, body, sender, reply_to, card.address, by)
            note = f"sent to {card.address}'s PO box in {folder.root}; its registration runs to {card.expires.isoformat(timespec='minutes')}"
        else:
            path = requests.hold(folder.root, target, body, sender, reply_to, by)
            note = f"{target} has no PO box yet; your message is held for it in {folder.root}, and its box opens when its watcher next runs"
    except sshsig.SigningError as error:
        print(f"Not sent: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    except (LookupError, ValueError, OSError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None

    print(receipts.message_id(path))
    print(note, file=sys.stderr)


def send(
    target: str,
    body: str,
    sender: str,
    reply_for: ReplyFor,
    config: po_box_config.PoBoxConfig,
) -> None:
    """Prints the message ID, or exits 1 with the reason it wasn't sent.

    *reply_for* gives the sender's own PO box address in the folder the message goes through.
    A lemon with no PO box gets the message held as a request, which opens its box.
    """
    folders = _attached(config)
    try:
        folder, card = _route(folders, target, datetime.datetime.now(datetime.UTC))
    except (LookupError, ValueError, OSError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None

    _deliver(folder, card, target, body, sender, reply_for, seal.signer(config))


def send_to_box(
    folder: po_box_config.Folder,
    card: cards.Card,
    body: str,
    sender: str,
    reply_for: ReplyFor,
    by: seal.Signer | None,
) -> None:
    """`send` to *card*'s box only; exits 1 if it closed or expired since it was found."""
    current = cards.read(card.folder)
    if current is None or current.expired(datetime.datetime.now(datetime.UTC)):
        print(f"{card.address}'s PO box closed; nothing was sent", file=sys.stderr)
        raise SystemExit(1)

    _deliver(folder, current, card.address, body, sender, reply_for, by)
