"""Mail held for a lemon that has no PO box yet, at `<root>/requests/<owner>/<lemon>/`.

`<lemon>` is whatever the sender addressed: the Lemon-ID or its name half. That lemon's
watcher opens its box when it finds mail held under either name, and moves the mail into
its inbox. Senders write here; only the addressed owner's lemonaid moves anything out.
"""

from collections import abc
from pathlib import Path

from ..brief import identity
from ..log import get_logger
from . import cards, inbox, seal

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


def deliver(root: Path, card: cards.Card) -> int:
    moved = 0
    for path in waiting(root, card.owner, card.lemon_id):
        try:
            path.rename(card.inbox / path.name)
        except FileNotFoundError:
            continue
        moved += 1
    if moved:
        _log.info("delivered %d held message(s) to %s", moved, card.address)
    return moved
