"""A lemon's PO box inbox, which teammates' lemonaids write and only its owner reads.

Receiving records the message in the local mailbox's `done/`, then moves it to
`inbox/read/`, where it stays `keep_read_days`. Callers hold the local mailbox's receive
lock, so no lock file is written into the synced folder. A file too large or not UTF-8 is
received as a notice in its place, so it never blocks the messages behind it, and so is one
held back as forged (see `verdict`).
"""

import datetime
import itertools
import os
import time
from collections import abc
from pathlib import Path

from .. import po_box_config
from ..home import journal
from ..log import get_logger
from ..messages import store
from . import cards, seal, verdict

_log = get_logger("po_box.inbox")

READ = "read"
MAX_BYTES = 16 * 1024
LABEL = verdict.LABEL


def _messages(folder: Path) -> list[Path]:
    """The message files in *folder*, leaving out the note Obsidian's folder-note plugin
    adds to a synced folder, named after the folder itself."""
    return sorted(
        p
        for p in folder.glob("*.md")
        if p.is_file() and not p.is_symlink() and p.stem != folder.name
    )


def _writable(folder: Path) -> bool:
    return not folder.exists() or os.access(folder, os.W_OK)


def pending(inbox: Path) -> list[Path]:
    """Unread messages, or none when the inbox or its `read/` is a link out of the folder,
    or lemonaid can't move messages out of it, so they would arrive again on every pass."""
    if not inbox.is_dir() or inbox.is_symlink() or (inbox / READ).is_symlink():
        return []

    if not (_writable(inbox) and _writable(inbox / READ)):
        return []

    return _messages(inbox)


def _reply_to(text: str) -> str:
    """The `Reply-To:` address in *text*'s header lines, or "" when the sender gave none."""
    for line in text.splitlines():
        if not line.strip():
            return ""

        if line.startswith("Reply-To:"):
            return line.removeprefix("Reply-To:").strip()

    return ""


def _how_to_reply(text: str) -> str:
    address = _reply_to(text)
    return (
        f"Reply with `lemonaid tell {address} <message>`."
        if address
        else "Its sender gave no PO box to reply to."
    )


def _unused(path: Path, taken: abc.Container[Path] = ()) -> Path:
    """*path*, or the first free numbered name beside it when a copy of the message already took
    it, so a replayed message never overwrites the record of the one it copies."""
    names = itertools.chain(
        [path], (path.with_name(f"{path.stem}.copy-{n}{path.suffix}") for n in itertools.count(1))
    )
    return next(free for free in names if free not in taken and not free.exists())


def destinations(messages: abc.Iterable[Path]) -> dict[Path, Path]:
    """Where each of *messages* will be kept in `read/`, distinct from each other and from what is
    there now. Chosen before any is labeled, so a notice names the file its message becomes even
    when an earlier claim in the batch expires an old one."""
    kept: dict[Path, Path] = {}
    for message in messages:
        kept[message] = _unused(message.parent / READ / message.name, kept.values())
    return kept


def labeled(path: Path, kept: Path, judge: verdict.Judge = verdict.unjudged) -> str:
    """*kept*: where *path* will be once read, which a notice that holds it back names."""
    size = path.stat().st_size
    if size > MAX_BYTES:
        return f"{LABEL}\n\nA {size}-byte message, over the {MAX_BYTES}-byte limit, was not delivered. It is at {kept}.\n"

    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return f"{LABEL}\n\nA message that isn't UTF-8 text was not delivered. It is at {kept}.\n"

    found = judge(path, text)
    if found.kind == "forged" or found.held:
        return verdict.held_back(found, kept)

    shown = found.shown or text
    return f"{verdict.heading(found)} {_how_to_reply(shown)}\n\n{shown}"


def _forget_old(read_dir: Path, keep_days: int) -> None:
    cutoff = time.time() - keep_days * 86400
    for path in _messages(read_dir):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except FileNotFoundError:
            continue


def claim(
    message: Path, local_mailbox: Path, keep_days: int, text: str, kept: Path
) -> tuple[Path, str]:
    """(*kept*, where *message* now is in `read/`, *text*); it stays pending if this fails."""
    record = _unused(local_mailbox / "done" / message.name)
    record.parent.mkdir(parents=True, exist_ok=True)
    journal.write_atomic(record, text)
    read_dir = message.parent / READ
    try:
        read_dir.mkdir(exist_ok=True)
        message.rename(kept)
    except OSError:
        record.unlink(missing_ok=True)
        raise

    try:
        kept.touch()  # its modified time becomes when it was read, for _forget_old
        _forget_old(read_dir, keep_days)
    except OSError as error:
        _log.warning("received %s, but cleaning up %s failed: %s", kept.name, read_dir, error)
    return kept, text


def take_next(
    inbox: Path, local_mailbox: Path, keep_days: int, judge: verdict.Judge = verdict.unjudged
) -> tuple[Path, str] | None:
    for path in pending(inbox):
        try:
            kept = _unused(path.parent / READ / path.name)
            return claim(path, local_mailbox, keep_days, labeled(path, kept, judge), kept)
        except FileNotFoundError:
            continue

    return None


def _renew(card_folder: Path, now: datetime.datetime) -> None:
    """Renew the card when due; a folder that can't be written still has its mail read."""
    card = cards.read(card_folder)
    try:
        if card is not None:
            cards.renew_if_due(card, now)
    except OSError as error:
        _log.warning("can't renew the PO box card in %s: %s", card_folder, error)


def take_own(
    local_mailbox: Path, config: po_box_config.PoBoxConfig, judge: verdict.Judge
) -> tuple[Path, str] | None:
    """The oldest unread message in this lemon's own PO boxes, renewing each card when due."""
    now = datetime.datetime.now(datetime.UTC)
    boxes = [
        card.inbox
        for folder in po_box_config.attached(config)
        if (card := cards.registered(folder.root, folder.owner, local_mailbox.name))
    ]
    for box in boxes:
        _renew(box.parent, now)
    if not boxes:
        return None

    local_mailbox.mkdir(parents=True, exist_ok=True)
    with store.receive_lock(local_mailbox) as held:
        if not held:
            return None

        return next(
            (
                taken
                for box in boxes
                if (taken := take_next(box, local_mailbox, config.keep_read_days, judge))
            ),
            None,
        )


def send(
    folder: Path,
    body: str,
    sender: str,
    reply_to: str = "",
    to: str = "",
    by: seal.Signer | None = None,
) -> Path:
    """Write a message for *to* into *folder*, a PO box inbox or a held request's folder,
    signed when *by* is given. Raises sshsig.SigningError when it can't be signed."""
    if not body.strip():
        raise ValueError("Message cannot be empty")

    if len(body.encode("utf-8")) > MAX_BYTES:
        raise ValueError(f"A PO box message is at most {MAX_BYTES} bytes")

    if by is None:
        return store.write(folder, body, sender, reply_to=reply_to)

    path = store.new_path(folder)
    now = datetime.datetime.now(datetime.UTC)
    text = seal.text(path.stem, sender, reply_to, to, body, by, now)
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError(
            f"A signed PO box message, with its signature, is at most {MAX_BYTES} bytes"
        )

    return store.place(path, text)


def unread_to_local(inbox: Path, local_mailbox: Path, judge: verdict.Judge) -> int:
    """Move every unread message into the local mailbox, where the lemon still reads it."""
    moved = 0
    for path, kept in destinations(pending(inbox)).items():
        local_mailbox.mkdir(parents=True, exist_ok=True)
        journal.write_atomic(_unused(local_mailbox / path.name), labeled(path, kept, judge))
        kept.parent.mkdir(exist_ok=True)
        path.rename(kept)
        moved += 1
    return moved
