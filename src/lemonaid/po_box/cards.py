"""A lemon's PO box registration: a card at `<root>/<owner>/<Lemon-ID>/lemon.md`.

Only the owner's lemonaid writes or removes a card. A card past `expires` counts as gone,
so a lemon on a machine that stopped running drops out without anyone deleting it.
"""

import dataclasses
import datetime
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

from .. import po_box_config
from ..brief import frontmatter, identity
from ..home import journal

CARD = "lemon.md"
INBOX = "inbox"
LIFETIME = datetime.timedelta(days=2)
RENEW_WITHIN = datetime.timedelta(days=1)


@dataclass(frozen=True)
class Card:
    folder: Path
    owner: str
    lemon_id: str
    title: str
    area: str
    registered: datetime.datetime
    expires: datetime.datetime

    @property
    def address(self) -> str:
        return f"{self.owner}/{self.lemon_id}"

    @property
    def inbox(self) -> Path:
        return self.folder / INBOX

    def expired(self, now: datetime.datetime) -> bool:
        return now >= self.expires


def folder(root: Path, owner: str, lemon_id: str) -> Path:
    for name in (owner, lemon_id):
        if not identity.valid(name):
            raise ValueError(f"Not safe as a PO box folder name: {name!r}")

    if owner in po_box_config.RESERVED:
        raise ValueError(
            f"{owner!r} can't be a PO box owner; it names a folder in the shared folder"
        )

    return root / owner / lemon_id


def _text(card: Card) -> str:
    fields = {
        "lemon-id": card.lemon_id,
        "owner": card.owner,
        "area": card.area,
        "registered": card.registered.isoformat(timespec="seconds"),
        "expires": card.expires.isoformat(timespec="seconds"),
    }
    return f"---\n{yaml.safe_dump(fields, sort_keys=False)}---\n# {card.title}\n"


def _save(card: Card) -> Card:
    card.inbox.mkdir(parents=True, exist_ok=True)
    journal.write_atomic(card.folder / CARD, _text(card))
    return card


def title_of(body: str) -> str:
    return next((line[2:].strip() for line in body.splitlines() if line.startswith("# ")), "")


def _linked(card_folder: Path) -> bool:
    """Whether the owner folder, the card folder or its inbox is a link, which could lead outside the PO box root."""
    return any(p.is_symlink() for p in (card_folder.parent, card_folder, card_folder / INBOX))


def read(card_folder: Path) -> Card | None:
    """The card in *card_folder*, or None when there is none, lemonaid can't read it, or it is linked."""
    if _linked(card_folder):
        return None

    try:
        text = (card_folder / CARD).read_text(encoding="utf-8")
        fields = frontmatter.fields(text)
        return Card(
            folder=card_folder,
            owner=card_folder.parent.name,
            lemon_id=card_folder.name,
            title=title_of(frontmatter.split(text)[1]),
            area=str(fields.get("area") or ""),
            registered=datetime.datetime.fromisoformat(str(fields["registered"])),
            expires=datetime.datetime.fromisoformat(str(fields["expires"])),
        )
    except (OSError, UnicodeError, ValueError, KeyError, TypeError):
        return None


def register(
    root: Path,
    owner: str,
    lemon_id: str,
    title: str,
    area: str,
    now: datetime.datetime,
) -> Card:
    """Write or renew the card, keeping the first registration time.

    Raises ValueError when a folder on the way to the card is a link, which could lead outside
    the shared folder.
    """
    where = folder(root, owner, lemon_id)
    if _linked(where):
        raise ValueError(f"Not writing a PO box card through a link: {where}")

    old = read(where)
    return _save(
        Card(
            where,
            owner,
            lemon_id,
            title,
            area,
            old.registered if old else now,
            now + LIFETIME,
        )
    )


def renew_if_due(card: Card, now: datetime.datetime) -> Card:
    if card.expires - now > RENEW_WITHIN:
        return card

    return _save(dataclasses.replace(card, expires=now + LIFETIME))


def remove(card: Card) -> None:
    shutil.rmtree(card.folder)


def registered(root: Path | None, owner: str, lemon_id: str) -> Card | None:
    """This machine's card for *lemon_id*, or None when PO boxes aren't set up or it isn't registered."""
    if root is None or not owner:
        return None

    try:
        return read(folder(root, owner, lemon_id))
    except ValueError:
        return None
