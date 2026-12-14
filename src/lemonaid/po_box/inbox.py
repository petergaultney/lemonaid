"""A lemon's PO box inbox, which teammates' lemonaids write and only its owner reads.

Receiving records the message in the local mailbox's `done/`, then moves it to
`inbox/read/`, where it stays `keep_read_days`. Callers hold the local mailbox's receive
lock, so no lock file is written into the synced folder. A file too large or not UTF-8 is
received as a notice in its place, so it never blocks the messages behind it, and so is one
held back as forged (see `verdict`). One held back as unverified waits unread in
`inbox/quarantine/` instead (see `quarantine`).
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
from . import cards, quarantine, seal, verdict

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


def usable(inbox: Path) -> bool:
    """False when the inbox, its `read/` or its `quarantine/` is a link out of the folder, or
    lemonaid can't move messages out of them, so they would arrive again on every pass."""
    kept = (inbox / READ, inbox / quarantine.FOLDER)
    if not inbox.is_dir() or inbox.is_symlink() or any(folder.is_symlink() for folder in kept):
        return False

    return _writable(inbox) and all(_writable(folder) for folder in kept)


def pending(inbox: Path) -> list[Path]:
    return _messages(inbox) if usable(inbox) else []


def released(
    inbox: Path, keep_held_days: int, judge: verdict.Judge, policy: str, local_mailbox: Path
) -> list[Path]:
    """Quarantined messages to receive now, because *judge*, built from *policy*, no longer
    holds them."""
    if not usable(inbox):
        return []

    stamp = quarantine.stamp_for(local_mailbox, inbox)
    return quarantine.releasable(inbox, keep_held_days, MAX_BYTES, judge, policy, stamp)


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


def _taken(inbox: Path, name: str, message: Path) -> bool:
    places = (inbox / READ / name, inbox / quarantine.FOLDER / name)
    return any(place.exists() and place != message for place in places)


def destinations(messages: abc.Iterable[Path]) -> dict[Path, str]:
    """The name each of *messages* is kept under, in `read/` or `quarantine/`, distinct from each
    other and from what either holds now. Chosen before any is labeled, so a notice names the file
    its message becomes even when an earlier claim in the batch expires an old one."""
    names: dict[Path, str] = {}
    for message in messages:
        inbox = quarantine.inbox_of(message)
        reserved = {name for other, name in names.items() if quarantine.inbox_of(other) == inbox}
        candidates = itertools.chain(
            [message.name],
            (f"{message.stem}.copy-{n}{message.suffix}" for n in itertools.count(1)),
        )
        names[message] = next(
            name for name in candidates if name not in reserved and not _taken(inbox, name, message)
        )
    return names


def labeled(
    path: Path, name: str, judge: verdict.Judge = verdict.unjudged, held_in: Path | None = None
) -> tuple[str, Path]:
    """(*path* labeled for its lemon, where it is kept under *name*), which a notice names.
    Held mail is kept in *held_in*, or by default the inbox's quarantine."""
    inbox = quarantine.inbox_of(path)
    read = inbox / READ / name
    held_at = (held_in or inbox / quarantine.FOLDER) / name
    size = path.stat().st_size
    if size > MAX_BYTES:
        return (
            f"{LABEL}\n\nA {size}-byte message, over the {MAX_BYTES}-byte limit, was not delivered. It is at {read}.\n",
            read,
        )

    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return (
            f"{LABEL}\n\nA message that isn't UTF-8 text was not delivered. It is at {read}.\n",
            read,
        )

    found = judge(inbox / path.name, text)
    if found.held:
        return verdict.held_back(found, held_at), held_at

    if found.kind == "forged":
        return verdict.held_back(found, read), read

    shown = found.shown or text
    held = " It was held back when it arrived." if path.parent.name == quarantine.FOLDER else ""
    return f"{verdict.heading(found)}{held} {_how_to_reply(shown)}\n\n{shown}", read


def _forget_old(read_dir: Path, keep_days: int) -> None:
    cutoff = time.time() - keep_days * 86400
    for path in _messages(read_dir):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except FileNotFoundError:
            continue


def _record_name(message: Path, kept: Path) -> str:
    """The name of *message*'s local record: a held message's differs, so that once it is no
    longer held it isn't taken for a copy of itself."""
    held = kept.parent.name != READ
    return f"{message.stem}.held{message.suffix}" if held else message.name


def claim(
    message: Path, local_mailbox: Path, keep_days: int, text: str, kept: Path
) -> tuple[Path, str]:
    """(*kept*, where *message* now is in `read/` or `quarantine/`, *text*); it stays where it
    was if this fails."""
    record = _unused(local_mailbox / "done" / _record_name(message, kept))
    record.parent.mkdir(parents=True, exist_ok=True)
    journal.write_atomic(record, text)
    read_dir = kept.parent.parent / READ
    try:
        kept.parent.mkdir(exist_ok=True)
        message.rename(kept)
    except OSError:
        record.unlink(missing_ok=True)
        raise

    try:
        if kept.parent == read_dir:
            kept.touch()  # its modified time becomes when it was read, for _forget_old
        _forget_old(read_dir, keep_days)
    except OSError as error:
        _log.warning("received %s, but cleaning up %s failed: %s", kept.name, read_dir, error)
    return kept, text


def take_next(
    inbox: Path,
    local_mailbox: Path,
    keep_days: int,
    judge: verdict.Judge = verdict.unjudged,
    held_days: int = po_box_config.PoBoxConfig.keep_held_days,
    policy: str = "",
) -> tuple[Path, str] | None:
    for path in [*pending(inbox), *released(inbox, held_days, judge, policy, local_mailbox)]:
        try:
            text, kept = labeled(path, destinations([path])[path], judge)
            return claim(path, local_mailbox, keep_days, text, kept)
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
                if (
                    taken := take_next(
                        box,
                        local_mailbox,
                        config.keep_read_days,
                        judge,
                        config.keep_held_days,
                        verdict.policy(config),
                    )
                )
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


def unread_to_local(inbox: Path, local_mailbox: Path, judge: verdict.Judge, held_in: Path) -> int:
    """Move every unread message into the local mailbox, where the lemon still reads it. A message
    held back waits unread in *held_in*."""
    moved = 0
    for path, name in destinations(pending(inbox)).items():
        local_mailbox.mkdir(parents=True, exist_ok=True)
        text, kept = labeled(path, name, judge, held_in)
        if kept.exists():
            raise FileExistsError(f"not moving {path} over {kept}")

        journal.write_atomic(_unused(local_mailbox / _record_name(path, kept)), text)
        kept.parent.mkdir(parents=True, exist_ok=True)
        path.rename(kept)
        moved += 1
    return moved
