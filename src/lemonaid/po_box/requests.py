"""Mail held for a lemon that has no PO box yet, at `<root>/requests/<owner>/<lemon>/`.

`<lemon>` is whatever the sender addressed: the Lemon-ID or its name half. That lemon's
watcher opens its box when it finds mail held under either name, and moves the mail into
its inbox. Senders write here; only the addressed owner's lemonaid moves anything out.
Mail quarantined in a box that closes waits in `quarantine/` here, and returns to the
box's quarantine when it opens again, keeping its age.
"""

from collections import abc
from pathlib import Path

from ..brief import identity
from ..log import get_logger
from . import cards, inbox, quarantine, seal

_log = get_logger("po_box.requests")

REQUESTS = "requests"


def _folder(root: Path, owner: str, lemon: str) -> Path:
    for name in (owner, lemon):
        if not identity.valid(name):
            raise ValueError(f"Not safe as a PO box folder name: {name!r}")

    return root / REQUESTS / owner / lemon


def _linked(folder: Path) -> bool:
    return any(p.is_symlink() for p in (folder.parent.parent, folder.parent, folder))


def hold(
    root: Path, address: str, body: str, sender: str, reply_to: str, by: seal.Signer | None
) -> Path:
    """Write a message for `owner/lemon`, to be delivered once that lemon opens its box."""
    owner, _, lemon = address.partition("/")
    folder = _folder(root, owner, lemon)
    if _linked(folder):
        raise ValueError(f"Not writing a held message through a link: {folder}")

    return inbox.send(folder, body, sender, reply_to, address, by)


def _folders(root: Path, owner: str, lemon_id: str) -> abc.Iterator[Path]:
    for name in dict.fromkeys((lemon_id, identity.brief_name(lemon_id))):
        if not name:
            continue

        try:
            folder = _folder(root, owner, name)
        except ValueError:
            continue
        if not _linked(folder):
            yield folder


def waiting(root: Path, owner: str, lemon_id: str) -> list[Path]:
    """Messages held for *lemon_id*, addressed by its Lemon-ID or its name half."""
    return [path for folder in _folders(root, owner, lemon_id) for path in inbox.pending(folder)]


def _move(paths: abc.Iterable[Path], to: Path) -> int:
    if to.is_symlink():
        _log.warning("not moving mail through a link: %s", to)
        return 0

    moved = 0
    for path in paths:
        to.mkdir(parents=True, exist_ok=True)
        if (to / path.name).exists():
            _log.warning("not moving %s over a message of the same name in %s", path, to)
            continue

        try:
            path.rename(to / path.name)
        except FileNotFoundError:
            continue
        moved += 1
    return moved


def parked(root: Path, card: cards.Card) -> Path:
    """Where quarantined mail waits while *card*'s box is closed. Refused when a message of the
    box's could only go there under a name another already has, since renaming a signed
    message breaks its signature."""
    folder = _folder(root, card.owner, card.lemon_id)
    if _linked(folder) or (folder / quarantine.FOLDER).is_symlink():
        raise ValueError(f"Not keeping quarantined mail through a link: {folder}")

    if card.inbox.exists() and not inbox.usable(card.inbox):
        raise ValueError(f"Can't move mail out of {card.inbox}")

    leaving = [*inbox.pending(card.inbox), *quarantine.held_files(card.inbox / quarantine.FOLDER)]
    if taken := [p.name for p in leaving if (folder / quarantine.FOLDER / p.name).exists()]:
        raise FileExistsError(f"already kept in {folder / quarantine.FOLDER}: {', '.join(taken)}")

    return folder / quarantine.FOLDER


def park(card: cards.Card, parked_in: Path) -> int:
    """Move the quarantine of a box about to close to *parked_in*, from `parked`."""
    return _move(quarantine.held_files(card.inbox / quarantine.FOLDER), parked_in)


def deliver(root: Path, card: cards.Card) -> int:
    moved = _move(waiting(root, card.owner, card.lemon_id), card.inbox)
    if moved:
        _log.info("delivered %d held message(s) to %s", moved, card.address)
    for folder in _folders(root, card.owner, card.lemon_id):
        _move(quarantine.held_files(folder / quarantine.FOLDER), card.inbox / quarantine.FOLDER)
    return moved
