"""A vault note read in a lemon's brief pane, on a device that may lack the vault.

The stand serves only a note its lemon's brief links to now: the brief is read again on every
request, so taking the last link out of it stops the note being served on the next one. A note is
a regular `.md` file under a root in `[brief] vaults`, named by its vault and its path in it as an
`obsidian://open` link names it; it is opened one directory at a time without following a symlink.
"""

import functools
import hashlib
import os
import socket
import stat
import typing as ty
import urllib.parse
from collections import abc
from pathlib import Path, PurePosixPath

from ..brief import attached, links
from ..doc_plugins import document
from ..inbox import db
from ..plugins.command import Plugins
from . import note_threads

MAX_BYTES = 2_000_000
_HIDDEN = os.O_NOFOLLOW | os.O_CLOEXEC
NOT_LINKED = "the brief doesn't link to that note"


class Note(ty.NamedTuple):
    vault: str
    file: str  # its path in the vault, `/`-separated, ending in `.md`


class Opened(ty.NamedTuple):
    text: str
    changed: float  # its modification time, in seconds
    file: tuple[int, int] = (0, 0)  # the device and inode of the file this text was read from


def note(vault: object, file: object) -> Note | None:
    """The note named by *vault* and *file*, an `obsidian://open` link's `file`, which may leave out
    `.md` or end in a heading; None for a path that could leave the vault."""
    if not isinstance(vault, str) or not isinstance(file, str) or not vault or "\0" in file:
        return None

    path = file.split("#", 1)[0]
    if not path:
        return None

    path = path if path.lower().endswith(".md") else f"{path}.md"
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or any(p in ("..", ".") for p in path.split("/")):
        return None

    return Note(vault, "/".join(parts))


def _linked_by(url: str) -> Note | None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() != "obsidian" or parts.netloc.lower() != "open":
        return None

    asked = urllib.parse.parse_qs(parts.query)
    return note((asked.get("vault") or [""])[0], (asked.get("file") or [""])[0])


def linked(brief: str, roots: abc.Collection[Path]) -> frozenset[Note]:
    """The notes *brief* links to, as its pane shows them: by `obsidian://open` link, or by a path
    under one of *roots*, which the pane shows as one."""
    shown = links.linkify(brief, roots)
    return frozenset(n for url in links.destinations(shown) if (n := _linked_by(url)))


def brief_text(channel: str) -> str:
    with db.connect() as conn:
        path = attached.by_channel(conn, [channel]).get(channel)
    if path is None:
        return ""

    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def of_brief(channel: str, roots: abc.Collection[Path]) -> frozenset[Note]:
    """The notes the brief attached to *channel* links to, in vaults this machine has."""
    served = {root.name for root in roots}
    return frozenset(n for n in linked(brief_text(channel), roots) if n.vault in served)


def digest(text: str) -> str:
    """What the page sends back to say which text of a note it read."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def folder(root: Path, file: str) -> int:
    """A descriptor of the folder holding *file* under *root*, reached without following a
    symlink below *root*; the caller closes it. Raises OSError."""
    at = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    for name in file.split("/")[:-1]:
        try:
            inner = os.open(name, os.O_RDONLY | os.O_DIRECTORY | _HIDDEN, dir_fd=at)
        finally:
            os.close(at)
        at = inner
    return at


def opened(at: int, name: str) -> Opened:
    """The regular file *name* in the folder *at*, not followed if it is a symlink. Raises OSError,
    ValueError or UnicodeDecodeError."""
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | _HIDDEN, dir_fd=at)
    with os.fdopen(fd, "rb") as found:
        about = os.fstat(found.fileno())
        if not stat.S_ISREG(about.st_mode):
            raise ValueError("that isn't a regular file")

        content = found.read(MAX_BYTES + 1)
        if about.st_size > MAX_BYTES or len(content) > MAX_BYTES:
            raise ValueError(f"the note is over {MAX_BYTES // 1_000_000} MB")

        return Opened(content.decode("utf-8"), about.st_mtime, (about.st_dev, about.st_ino))


def _open(root: Path, file: str) -> Opened:
    at = folder(root, file)
    try:
        return opened(at, file.rsplit("/", 1)[-1])
    finally:
        os.close(at)


def root_of(vault: str, roots: abc.Iterable[Path]) -> Path | None:
    return next((r.expanduser().resolve() for r in roots if r.name == vault), None)


class _Unfiltered(Exception):
    """A plugin failed, so where passages show can't be told now."""


@functools.lru_cache(maxsize=16)
def _placed_once(
    plugins: Plugins, path: Path, text: str, shown: str, spans: tuple[tuple[int, int], ...]
) -> tuple[tuple[int, int] | None, ...]:
    """`note_threads.placed`, kept, since the page reads an unchanged note again every few seconds.
    A failure raises, so it isn't kept."""

    def filtered(marked: str) -> str:
        found = document.body(plugins, path, marked)
        if found is None:
            raise _Unfiltered

        return found

    return tuple(note_threads.placed(text, shown, spans, filtered))


def _placed(
    plugins: Plugins, path: Path, text: str, shown: str | None, spans: tuple[tuple[int, int], ...]
) -> tuple[tuple[int, int] | None, ...]:
    nowhere = (None,) * len(spans)
    if shown is None:
        return nowhere

    try:
        return _placed_once(plugins, path, text, shown, spans)
    except _Unfiltered:
        return nowhere


def read(
    channel: str, vault: object, file: object, roots: abc.Collection[Path], plugins: Plugins
) -> dict:
    """The note, as the brief pane shows it, or the problem that stops it: its text without the
    comments the document *plugins* find, their threads each on its passage in that text, and where
    and when it was last written."""
    asked = note(vault, file)
    root = root_of(asked.vault, roots) if asked else None
    if asked is None or root is None or asked not in of_brief(channel, roots):
        return {"problem": NOT_LINKED}

    try:
        opened = _open(root, asked.file)
    except FileNotFoundError:
        return {"problem": "the note isn't on this machine"}
    except (OSError, ValueError, UnicodeDecodeError) as error:
        return {"problem": f"can't read the note: {error}"}

    path = root / asked.file
    body = document.body(plugins, path, opened.text)
    found = note_threads.located(
        document.threads(plugins, path, opened.text, ()),
        lambda spans: _placed(tuple(plugins), path, opened.text, body, spans),
        opened.text,
    )
    return {
        "vault": asked.vault,
        "file": asked.file,
        "text": opened.text if body is None else body,
        "comments_shown": body is None,
        "threads": note_threads.for_page(found),
        "host": socket.gethostname(),
        "changed": opened.changed,
        "digest": digest(opened.text),
    }
