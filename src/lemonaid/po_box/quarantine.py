"""Mail held back as unverified waits unread in `inbox/quarantine/`, outside the inbox's new
mail. Its quarantine is judged again when the settings that decide holding change, and at
least hourly for refreshed GitHub keys; a message no longer held, because its sender has become
trusted or its folder stopped holding, is received as if it had just arrived. A message held
longer than `keep_held_days` is deleted. A stamp in the lemon's own mailbox, never in the
shared folder, records a scan that released nothing, so reading the inbox costs one small read
until then.
"""

import hashlib
import time
from pathlib import Path

from ..home import journal
from ..log import get_logger
from . import verdict

_log = get_logger("po_box.quarantine")

FOLDER = "quarantine"
_RESCAN_SECONDS = 3600


def inbox_of(message: Path) -> Path:
    """The inbox *message* arrived in, whether it is there or quarantined."""
    return message.parent.parent if message.parent.name == FOLDER else message.parent


def held_files(folder: Path) -> list[Path]:
    """The messages in a quarantine *folder*, leaving out an Obsidian folder note."""
    if not folder.is_dir() or folder.is_symlink():
        return []

    return sorted(
        p
        for p in folder.glob("*.md")
        if p.is_file() and not p.is_symlink() and p.stem != folder.name
    )


def _still_held(inbox: Path, path: Path, max_bytes: int, judge: verdict.Judge) -> bool:
    """A file too large or not UTF-8 is not held: it is received as a notice instead."""
    with path.open("rb") as file:
        raw = file.read(max_bytes + 1)
    if len(raw) > max_bytes:
        return False

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return False

    return judge(inbox / path.name, text).held


def _settled(stamp: Path, policy: str, now: float) -> bool:
    try:
        return stamp.read_text() == policy and stamp.stat().st_mtime > now - _RESCAN_SECONDS
    except OSError:
        return False


def stamp_for(local_mailbox: Path, inbox: Path) -> Path:
    return local_mailbox / ".quarantine" / hashlib.sha256(str(inbox).encode()).hexdigest()[:16]


def releasable(
    inbox: Path,
    keep_days: int,
    max_bytes: int,
    judge: verdict.Judge,
    policy: str,
    stamp: Path,
) -> list[Path]:
    """The quarantined messages in *inbox* that *judge* no longer holds, after deleting those
    held longer than *keep_days*. Callers check the inbox is safe to move files out of first,
    and build *judge* from the settings *policy* digests."""
    now = time.time()
    if _settled(stamp, policy, now):
        return []

    cutoff = now - keep_days * 86400
    released = []
    for path in held_files(inbox / FOLDER):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                continue

            if not _still_held(inbox, path, max_bytes, judge):
                released.append(path)
        except OSError as error:
            _log.warning("can't judge quarantined %s again: %s", path, error)
    if not released:
        try:
            stamp.parent.mkdir(parents=True, exist_ok=True)
            journal.write_atomic(stamp, policy)
        except OSError as error:
            _log.warning("can't record judging %s: %s", inbox / FOLDER, error)
    return released
