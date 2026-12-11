"""Finding PO boxes across the shared folder, whichever layout their owners' lemonaid wrote.

An owner's lemonaid on an older release keeps its cards at `<root>/lemons/<owner>/<Lemon-ID>/`.
Those boxes are read here so a sender on a newer release still reaches them; where the same
address has a card in both layouts, the newer one wins.
"""

import datetime
from collections import abc
from pathlib import Path

from .. import po_box_config
from ..brief import identity
from . import cards, legacy


class NoBox(LookupError):
    """No card at an address, as against an expired, ambiguous or malformed one."""


def everyone(root: Path) -> abc.Iterator[cards.Card]:
    seen: set[str] = set()
    for pattern_root in (root, legacy.lemons_dir(root)):
        for card_file in sorted(pattern_root.glob(f"*/*/{cards.CARD}")):
            if pattern_root == root and card_file.parts[-3] in po_box_config.RESERVED:
                continue

            if (card := cards.read(card_file.parent)) is not None and card.address not in seen:
                seen.add(card.address)
                yield card


def _exact(root: Path, owner: str, name: str) -> cards.Card | None:
    if not identity.valid(name):
        return None

    try:
        return cards.read(cards.folder(root, owner, name)) or cards.read(
            legacy.lemons_dir(root) / owner / name
        )
    except ValueError:
        return None


def find(root: Path, address: str, now: datetime.datetime) -> cards.Card:
    """The live card for `owner/<Lemon-ID or its name half>`; LookupError names why not."""
    owner, _, name = address.partition("/")
    if not owner or not name:
        raise LookupError(f"A PO box address is owner/lemon: {address!r}")

    exact = _exact(root, owner, name)
    matches = (
        [exact]
        if exact
        else [
            card
            for card in everyone(root)
            if card.owner == owner and identity.brief_name(card.lemon_id) == name
        ]
    )
    if not matches:
        raise NoBox(f"No lemon has a PO box at {address}")

    if len(matches) > 1:
        raise LookupError(f"{address} matches {', '.join(c.lemon_id for c in matches)}")

    card = matches[0]
    if card.expired(now):
        raise LookupError(f"{card.address} registration expired {card.expires.isoformat()}")

    return card
