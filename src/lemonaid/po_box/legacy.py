"""The older layout, `<root>/lemons/<owner>/<Lemon-ID>/`, and the move out of it.

Each owner's lemonaid moves only its own `<root>/lemons/<owner>/` up to `<root>/<owner>/`.
A lemonaid on the older release keeps writing the old layout, so its cards stay where
`directory` still reads them, and mail sent to its boxes lands in their own inbox folders.
"""

import shutil
from pathlib import Path

from ..log import get_logger

_log = get_logger("po_box.legacy")


def lemons_dir(root: Path) -> Path:
    return root / "lemons"


def _move_mail(source_inbox: Path, target_inbox: Path) -> None:
    """Move messages the target doesn't already hold; the rest stay in the old folder."""
    target_inbox.mkdir(parents=True, exist_ok=True)
    for path in sorted(source_inbox.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue

        destination = target_inbox / path.relative_to(source_inbox)
        if destination.exists():
            continue

        destination.parent.mkdir(parents=True, exist_ok=True)
        path.rename(destination)


def _move_box(old: Path, new: Path) -> None:
    if not new.exists():
        old.rename(new)
        return

    if new.is_symlink() or (new / "inbox").is_symlink():
        raise ValueError(f"{new} is a link")

    if (old / "inbox").is_dir():
        _move_mail(old / "inbox", new / "inbox")

    if any(p.is_file() for p in (old / "inbox").rglob("*")):
        raise ValueError(
            f"messages in {old / 'inbox'} collide with ones already in {new / 'inbox'}"
        )

    shutil.rmtree(old)


def migrate(root: Path, owner: str) -> int:
    """Move *owner*'s boxes up a level. Safe to repeat, and to run when the target already exists.

    A box already at its new address keeps its card, and the old box's messages move into its inbox.
    Returns how many boxes it moved or merged.
    """
    old_owner = lemons_dir(root) / owner
    if not old_owner.is_dir() or old_owner.is_symlink():
        return 0

    new_owner = root / owner
    if new_owner.is_symlink():
        _log.warning("not moving %s into the link %s", old_owner, new_owner)
        return 0

    new_owner.mkdir(exist_ok=True)
    moved = 0
    for old in sorted(old_owner.iterdir()):
        if old.is_symlink() or not old.is_dir():
            continue

        try:
            _move_box(old, new_owner / old.name)
        except (OSError, ValueError) as error:
            _log.warning("can't move PO box %s up to %s: %s", old, new_owner, error)
            continue

        moved += 1
    for leftover in (old_owner, lemons_dir(root)):
        try:
            leftover.rmdir()
        except OSError:
            break

    if moved:
        _log.info("moved %d PO box(es) from %s to %s", moved, old_owner, new_owner)
    return moved
