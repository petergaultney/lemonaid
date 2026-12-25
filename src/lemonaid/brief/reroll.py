"""Give a lemon a new name, carrying over everything recorded against its old Lemon-ID.

The old ID stays an alias of the new one, and its mailbox folder is left holding
only a forward, so a message addressed to it still reaches the lemon.
"""

import dataclasses
import re
import sqlite3
from pathlib import Path

from .. import home, messages
from ..threads import editing
from . import active_names, identity, name_words, names, store

_ATTEMPTS = 20
_LINE = re.compile(r"^(?:Brief-ID|Lemon-ID): .*$", re.MULTILINE)


@dataclasses.dataclass(frozen=True)
class Rerolled:
    old_id: str
    new_id: str


def _taken(conn: sqlite3.Connection, name: str, slug: str) -> bool:
    """Whether a lemon has, or had, *name* and *slug* as its Lemon-ID, in either order."""
    for lemon_id in (names.join_id(name, slug), f"{slug}.{name}"):
        row = conn.execute(
            "SELECT 1 FROM lemon_identities WHERE lemon_id = ?"
            " UNION SELECT 1 FROM lemon_aliases WHERE old_id = ?",
            (lemon_id, lemon_id),
        ).fetchone()
        if row is not None or messages.store.mailbox_for_id(lemon_id).exists():
            return True

    return False


def _new_id(
    conn: sqlite3.Connection, path: Path, old_id: str, chosen: str, words: name_words.Words
) -> str:
    old_name, old_description = names.split_id(old_id)
    slug = old_description if old_name else store.lemon_id_slug(path)
    held = active_names.held(conn, path) | {identity.brief_name(old_id).lower()}
    if chosen:
        name = names.chosen(chosen)
        if name == old_name:
            raise ValueError(f"{old_id} already has that name")

        new_id = names.join_id(name, slug)
        if _taken(conn, name, slug):
            raise ValueError(f"{new_id} is, or was, another lemon's Lemon-ID")

        if identity.brief_name(new_id).lower() in held:
            raise ValueError(f"{identity.brief_name(new_id)} is an active lemon's name")

        return new_id

    for _ in range(_ATTEMPTS):
        name = names.new(held, words)
        if not _taken(conn, name, slug):
            return names.join_id(name, slug)

        held.add(name.lower())

    raise ValueError(f"No free name for {slug} after {_ATTEMPTS} tries")


def _with_id(text: str, old_id: str, new_id: str) -> str:
    if identity.read(text) != old_id:
        raise store.ChangedUnderneath("The brief's Lemon-ID changed during the reroll")

    text = editing.renamed(text, identity.brief_name(new_id))
    return _LINE.sub(f"Brief-ID: {new_id}", text, count=1)


def _relabel(conn: sqlite3.Connection, path: Path, old_id: str, new_id: str) -> None:
    conn.execute("UPDATE lemon_identities SET lemon_id = ? WHERE path = ?", (new_id, str(path)))
    conn.execute("UPDATE lemon_parents SET lemon_id = ? WHERE lemon_id = ?", (new_id, old_id))
    conn.execute("UPDATE lemon_parents SET parent_id = ? WHERE parent_id = ?", (new_id, old_id))
    conn.execute("UPDATE lemon_aliases SET lemon_id = ? WHERE lemon_id = ?", (new_id, old_id))
    conn.execute("UPDATE lemon_group_members SET lemon_id = ? WHERE lemon_id = ?", (new_id, old_id))
    conn.execute("UPDATE tree_grafts SET lemon = ? WHERE lemon = ?", (new_id, old_id))
    conn.execute("UPDATE tree_grafts SET onto = ? WHERE onto = ?", (new_id, old_id))
    conn.execute("INSERT INTO lemon_aliases (old_id, lemon_id) VALUES (?, ?)", (old_id, new_id))


def _move_mailbox(old_id: str, new_id: str) -> None:
    """One rename carries pending messages, done/, and the lock files together."""
    old, new = messages.store.mailbox_for_id(old_id), messages.store.mailbox_for_id(new_id)
    if old.is_dir():
        old.rename(new)
    else:
        new.mkdir(parents=True)
    old.mkdir()
    (old / messages.store.FORWARD).write_text(new_id + "\n")


def _unmove_mailbox(old_id: str, new_id: str) -> None:
    """Undo as much of `_move_mailbox` as it got through."""
    old, new = messages.store.mailbox_for_id(old_id), messages.store.mailbox_for_id(new_id)
    if not new.is_dir():
        return

    (old / messages.store.FORWARD).unlink(missing_ok=True)
    if old.is_dir():
        old.rmdir()
    new.rename(old)


def reroll(
    conn: sqlite3.Connection,
    path: Path,
    chosen: str = "",
    words: name_words.Words = name_words.NONE,
) -> Rerolled:
    """Give the brief at *path* a new name: *chosen*, or the best free one *words* make, or a random one.

    Every brief and message write waits for this, so a message sent while it
    runs lands either before the move or behind the forward.
    """
    with home.guard.exclusive():
        old_id = identity.ensure(conn, path)
        path = path.resolve()
        conn.execute("BEGIN IMMEDIATE")
        moved = rewritten = False
        try:
            new_id = _new_id(conn, path, old_id, chosen, words)
            _relabel(conn, path, old_id, new_id)
            moved = True
            _move_mailbox(old_id, new_id)
            store.edit(path, lambda text: _with_id(text, old_id, new_id))
            rewritten = True
            conn.commit()
        except BaseException:
            conn.rollback()
            if rewritten:
                store.edit(path, lambda text: _with_id(text, new_id, old_id))
            if moved:
                _unmove_mailbox(old_id, new_id)
            raise

    return Rerolled(old_id, new_id)
