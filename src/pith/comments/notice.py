"""Which lemon replies the person hasn't read, and an inbox row in lemonaid for each file and
lemon that has some. pith keeps the unread replies itself, in its state directory
(`PITH_STATE_DIR`, else `~/.local/state/pith`), and only shows them through lemonaid's
`inbox add --under` and `inbox read`: lemonaid draws the row under the lemon that wrote the
replies, and drops it once read. The editor marks a reply read when the person reads it, and
a reply removed from its file (stripped, deleted) can't be read, so it goes too.

The two stores can't commit together. A change commits with its row marked `pending` (at a
new version), and only then asks lemonaid to show it; the row leaves `pending` only if no
change came after the version it showed. So a row whose update failed, or whose writer
stopped before or after lemonaid showed it, is shown again by the next change, and
`show_pending` does it on demand. Showing holds a lock of its own, so rows reach lemonaid
one writer at a time, each showing the state as it is when its turn comes, and a stale
count never lands after a newer one. Readers read a snapshot and never wait.
"""

import contextlib
import fcntl
import os
import pathlib
import sqlite3
import time
import typing as ty
from collections import abc

from .. import host
from . import model, parse

_PREFIX: ty.Final = "pith:"
_PREVIEW_LENGTH: ty.Final = 200
_SCHEMA: ty.Final = (
    "CREATE TABLE IF NOT EXISTS unread (lemon TEXT NOT NULL, path TEXT NOT NULL,"
    " comment TEXT NOT NULL, author TEXT NOT NULL, first_line TEXT NOT NULL, at REAL NOT NULL,"
    " PRIMARY KEY (lemon, path, comment))",
    "CREATE TABLE IF NOT EXISTS pending (lemon TEXT NOT NULL, path TEXT NOT NULL,"
    " version INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (lemon, path))",
    # lemonaid's id for each row we have shown, to read its status back in one step
    "CREATE TABLE IF NOT EXISTS shown (lemon TEXT NOT NULL, path TEXT NOT NULL,"
    " row_id INTEGER NOT NULL, PRIMARY KEY (lemon, path))",
)


def channel(path: pathlib.Path, lemon: str = "") -> str:
    """The inbox row for the replies *lemon* (its channel) wrote in *path*: a lemon's channel
    has no `|` and a path starts with `/`, so no two rows share one."""
    return f"{_PREFIX}{lemon}|{path.resolve()}"


def _state_dir() -> pathlib.Path:
    directory = pathlib.Path(os.environ.get("PITH_STATE_DIR") or "~/.local/state/pith").expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _db_path() -> pathlib.Path:
    return _state_dir() / "unread.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(), timeout=30, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")  # readers don't wait on a writer
    for statement in _SCHEMA:
        conn.execute(statement)
    return conn


@contextlib.contextmanager
def _writing() -> abc.Iterator[sqlite3.Connection]:
    """A change, committed whole or not at all."""
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")  # a change that fails partway changes nothing
            raise
        conn.execute("COMMIT")
    finally:
        conn.close()


@contextlib.contextmanager
def _changing() -> abc.Iterator[sqlite3.Connection]:
    """A change, committed with its rows pending, then shown."""
    with _writing() as conn:
        yield conn
    show_pending()


def _pending(conn: sqlite3.Connection, lemon: str, path: str) -> None:
    conn.execute(
        "INSERT INTO pending (lemon, path) VALUES (?, ?)"
        " ON CONFLICT (lemon, path) DO UPDATE SET version = version + 1",
        (lemon, path),
    )


@contextlib.contextmanager
def _showing_lock() -> abc.Iterator[int]:
    """The lock rows are shown under, as a file descriptor each lemonaid command inherits:
    a command that outlives its pith process still holds the lock until it ends, so no
    later writer's row lands before it."""
    with (_state_dir() / "showing.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield lock.fileno()


def show_pending() -> None:
    """Show every pending row as it is now. A row that can't be shown stays pending and the
    others are still shown; the first failure is raised after."""
    failures: list[Exception] = []
    with _showing_lock() as held:
        conn = _connect()
        try:
            for lemon, path, version in conn.execute(
                "SELECT lemon, path, version FROM pending"
            ).fetchall():
                try:
                    _drop_if_dismissed(conn, lemon, path)
                    row_id = _show(conn, lemon, path, held)
                except (host.Unavailable, ValueError) as error:
                    failures.append(error)
                    continue
                if row_id is not None:
                    conn.execute(
                        "INSERT OR REPLACE INTO shown VALUES (?, ?, ?)", (lemon, path, row_id)
                    )
                conn.execute(
                    "DELETE FROM pending WHERE lemon = ? AND path = ? AND version = ?",
                    (lemon, path, version),
                )
        finally:
            conn.close()
    if failures:
        raise failures[0]


def _preview(text: str) -> str:
    """One line of *text*, without control characters, short enough for a command argument."""
    flat = "".join(c if c.isprintable() else " " for c in text)
    return " ".join(flat.split())[:_PREVIEW_LENGTH]


class _Row(ty.NamedTuple):
    comments: tuple[str, ...]
    # each reply as `<id>@<when it was posted>`: an id can come back once its comment is
    # stripped, so a dismissal is matched on the reply it showed, not on the id alone
    versions: tuple[str, ...]
    message: str
    name: str


def _version(comment: str, at: float) -> str:
    return f"{comment}@{at!r}"


def _row(conn: sqlite3.Connection, lemon: str, path: str) -> _Row | None:
    """The row for *lemon*'s replies in *path* as it is now, or None when none is unread."""
    rows = conn.execute(
        "SELECT comment, author, first_line, at FROM unread WHERE lemon = ? AND path = ?"
        " ORDER BY at",
        (lemon, path),
    ).fetchall()
    if not rows:
        return None
    _, author, first_line, _ = rows[-1]
    return _Row(
        tuple(comment for comment, _, _, _ in rows),
        tuple(_version(comment, at) for comment, _, _, at in rows),
        f"{_preview(author)}: {_preview(first_line)}",
        f"↳ 💬 {_preview(pathlib.Path(path).name)} · {len(rows)} unread",
    )


def _show(conn: sqlite3.Connection, lemon: str, path: str, held: int) -> int | None:
    """Show the row as it is now, or mark it read once none is left; lemonaid's id for it."""
    target = pathlib.Path(path)
    now = _row(conn, lemon, path)
    if now is None:
        host.read_row(channel(target, lemon), held)
        return None
    return host.show_row(
        channel(target, lemon),
        now.message,
        now.name,
        lemon,
        target,
        now.comments,
        now.versions,
        held,
    )


def _drop_if_dismissed(conn: sqlite3.Connection, lemon: str, path: str) -> None:
    """If the person marked the row read in the inbox, the replies it showed (by id, which
    the row keeps in its metadata) are read: drop them, and keep any it didn't show yet,
    such as one whose update failed. A snoozed row isn't read, and when lemonaid can't say,
    keep them all. One reading of the row, so a snooze or a wake can't fall between two."""
    now = _row(conn, lemon, path)
    found = conn.execute(
        "SELECT row_id FROM shown WHERE lemon = ? AND path = ?", (lemon, path)
    ).fetchone()
    if now is None or found is None:
        return
    try:
        there = host.row(found[0])
    except (host.Unavailable, ValueError):
        return
    if there is None or there.get("status") != "read":
        return
    metadata = there.get("metadata")
    showed = metadata.get("replies") if isinstance(metadata, dict) else None
    if not isinstance(showed, list):
        return
    # the replies the person put away; any we couldn't show them yet stay unread, and so
    # does a new reply that reuses a dismissed one's id
    dismissed = [
        comment
        for comment, version in zip(now.comments, now.versions, strict=True)
        if version in showed
    ]
    conn.executemany(
        "DELETE FROM unread WHERE lemon = ? AND path = ? AND comment = ?",
        [(lemon, path, comment) for comment in dismissed],
    )


def replied(path: pathlib.Path, author: str, comment_id: str, body: str, lemon: str = "") -> None:
    """*lemon*, the replying lemon's channel, places the row under that lemon in the inbox."""
    first_line = body.strip().splitlines()[0] if body.strip() else ""
    resolved = str(path.resolve())
    with _changing() as conn:
        _drop_if_dismissed(conn, lemon, resolved)
        conn.execute(
            "INSERT OR REPLACE INTO unread VALUES (?, ?, ?, ?, ?, ?)",
            (lemon, resolved, comment_id, author, first_line, time.time()),
        )
        _pending(conn, lemon, resolved)


def unread_ids(path: pathlib.Path) -> list[str]:
    """The replies in `path` the person hasn't read, whichever lemon wrote them: a snapshot,
    which never waits on a writer."""
    if not _db_path().exists():
        return []
    conn = sqlite3.connect(_db_path(), timeout=30)
    try:
        rows = conn.execute(
            "SELECT comment FROM unread WHERE path = ? ORDER BY at", (str(path.resolve()),)
        ).fetchall()
    except sqlite3.OperationalError:  # no table yet
        return []
    finally:
        conn.close()
    return [comment for (comment,) in rows]


def lemon_of(path: pathlib.Path) -> str:
    """The lemon (its channel) whose latest reply in *path* the person hasn't read, else one whose
    row for *path* the inbox shows; "" for neither."""
    if not _db_path().exists():
        return ""
    resolved = str(path.resolve())
    conn = sqlite3.connect(_db_path(), timeout=30)
    try:
        found = (
            conn.execute(
                "SELECT lemon FROM unread WHERE path = ? AND lemon != '' ORDER BY at DESC LIMIT 1",
                (resolved,),
            ).fetchone()
            or conn.execute(
                "SELECT lemon FROM shown WHERE path = ? AND lemon != '' LIMIT 1", (resolved,)
            ).fetchone()
        )
    except sqlite3.OperationalError:  # no table yet
        return ""
    finally:
        conn.close()
    return found[0] if found else ""


def latest_unread(path: pathlib.Path, lemon: str) -> str | None:
    """The id of *lemon*'s latest reply in *path* the person hasn't read, or None. A reply
    whose inbox row the person marked read counts as read, as it does for the next change.
    It shows no pending rows: a caller only wants a line to open at, which one failing inbox
    update mustn't hold up."""
    if not _db_path().exists():
        return None
    resolved = str(path.resolve())
    try:
        with _writing() as conn:
            _drop_if_dismissed(conn, lemon, resolved)
            found = conn.execute(
                "SELECT comment FROM unread WHERE path = ? AND lemon = ? ORDER BY at DESC LIMIT 1",
                (resolved, lemon),
            ).fetchone()
    except sqlite3.Error:
        return None
    return found[0] if found else None


def seen(path: pathlib.Path, comment_ids: ty.Iterable[str]) -> None:
    """The person has read `comment_ids`, or they are gone from the file. A row stays while a
    reply that came after them is unread."""
    resolved = str(path.resolve())
    with _changing() as conn:
        lemons = conn.execute(
            "SELECT DISTINCT lemon FROM unread WHERE path = ?", (resolved,)
        ).fetchall()
        for (lemon,) in lemons:  # a row the person dismissed mustn't come back with a lower count
            _drop_if_dismissed(conn, lemon, resolved)
        for comment in set(comment_ids):
            for (lemon,) in conn.execute(
                "DELETE FROM unread WHERE path = ? AND comment = ? RETURNING lemon",
                (resolved, comment),
            ).fetchall():
                _pending(conn, lemon, resolved)


def comment_ids(text: str, kind: model.FileKind) -> set[str] | None:
    """The comments *text* holds, or None when its threads can't be read whole, since a
    comment missing from a partial read may only be unreadable."""
    doc = parse.parse(text, kind)
    if any(e.kind in ("section", "record") for e in doc.errors):
        return None
    return {c.id for c in doc.comments}


def removed(path: pathlib.Path, held: set[str] | None, after: str, kind: model.FileKind) -> None:
    """Of the comments `path` *held*, those not in *after* were removed (stripped or
    deleted), so the person can't read them any more: drop them from its rows. Only those:
    a comment it never held (one written to another editor's unsaved buffer, or added
    since) keeps its row. When either can't be read whole, we drop nothing."""
    held_after = comment_ids(after, kind)
    if held is None or held_after is None:
        return
    if gone := held - held_after:
        seen(path, gone)
