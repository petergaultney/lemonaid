"""Comments on the brief a lemon's page shows, kept in the brief file by a document plugin, such
as marj, so the lemon watching its own brief wakes for them.

Only the stand's owner reads or writes them. The stand comments only on the brief attached to the
lemon the page asks about, found again on every request and once more inside the write lock: the
page never names a file. A new comment's passage is the one the page shows where it was selected
(brief_passages), and the comment goes in only if the brief still holds the text the page drew it
from. As on a vault note, it is signed with the owner's name.
"""

import os
import tempfile
import threading
from collections import abc
from pathlib import Path

from ..brief import attached
from ..doc_plugins import document, write
from ..inbox import db
from ..plugins import running
from ..plugins.command import Plugin
from . import brief_passages, note_threads, thread_replies, vault_comments, vault_notes

NO_BRIEF = "this lemon has no brief"
NOT_OWNER = "only the stand's owner can comment on a brief, from a paired browser"
_lock = threading.Lock()  # one comment written at a time


def _brief(channel: str) -> Path | None:
    with db.connect() as conn:
        return attached.by_channel(conn, [channel]).get(channel)


def _where(text: str, span: tuple[int, int] | None) -> dict:
    shown = brief_passages.shown(text, span) if span else None
    return shown._asdict() if shown else {}


def read(channel: str, plugins: abc.Sequence[Plugin], owner: str) -> dict:
    """The brief's comment threads, each with where the page shows its passage, the digest of the
    text they were read from, and the name a comment is signed with."""
    if not owner:
        return {"problem": NOT_OWNER}

    path = _brief(channel)
    if path is None:
        return {"problem": NO_BRIEF}

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return {"problem": f"can't read the brief: {error}"}

    found = [
        note_threads.Located(r.plugin, t, None)
        for r in document.threads(plugins, path, text, ())
        for t in r.reading.threads
    ]
    return {
        "comments": bool(plugins),
        "author": owner,
        "brief": str(path),
        "digest": vault_notes.digest(text),
        "threads": [
            {**shown, "span": None, "where": _where(text, each.thread.span)}
            for shown, each in zip(note_threads.for_page(found), found, strict=True)
        ],
    }


def _replace(path: Path, read: str, text: str) -> None:
    fd, staged = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        os.chmod(staged, path.stat().st_mode & 0o7777)
        if path.read_text(encoding="utf-8") != read:
            raise ValueError("the brief changed while the comment was being added")

        os.replace(staged, path)
    except BaseException:
        Path(staged).unlink(missing_ok=True)
        raise


def _asked(sent: dict) -> brief_passages.Shown | str:
    where = sent.get("where")
    if not isinstance(where, dict) or not isinstance(where.get("block"), str):
        return "select the passage to comment on"
    if not all(type(where.get(k)) is int for k in ("start", "end")):
        return "select the passage to comment on"

    return brief_passages.Shown(where["block"], where["start"], where["end"])


def _added(channel: str, plugins: abc.Sequence[Plugin], signed: str, sent: dict, at: str) -> str:
    """Why the comment didn't go in, or ""."""
    path = _brief(channel)
    if path is None:
        return NO_BRIEF
    if str(path) != sent.get("brief"):
        return "the lemon has another brief now: read it again"

    text = path.read_text(encoding="utf-8")
    if vault_notes.digest(text) != sent.get("digest"):
        return "the brief changed since you read it: select the passage again"

    if thread := sent.get("thread"):
        plugin, key = thread_replies.found(plugins, path, text, thread)
        written = thread_replies.reply(plugin, key, path, text, signed, sent["body"], at)
    else:
        asked = _asked(sent)
        where = asked if isinstance(asked, str) else brief_passages.span(text, asked)
        if isinstance(where, str):
            return where

        written = write.by_first(plugins, path, text, signed, where, sent["body"], at)
    if written is not None:
        _replace(path, text, written)
    return ""


def add(channel: str, sent: dict, plugins: abc.Sequence[Plugin], owner: str, at: str) -> dict:
    """*sent* is the browser's: the `brief` path and `digest` of the brief it drew, `where` the
    page shows the passage selected (brief_passages.Shown) or the `thread` a reply answers, the
    comment's `body`, and the name it `confirmed` the comment is from. *owner* is the name to sign
    with, and *at* is the time now."""
    signed = vault_comments.author(owner, sent.get("confirmed"))
    if signed is None:
        return {"problem": NOT_OWNER}
    if not isinstance(sent.get("body"), str) or not sent["body"].strip():
        return {"problem": "write the comment first"}

    try:
        with _lock:
            problem = _added(channel, plugins, signed, sent, at)
    except write.Unconfirmed as error:
        problem = f"the comment may or may not be in the brief ({error}): read it again before you send it again"
    except running.Failed as error:
        problem = f"the comment wasn't added: {error}"
    except (OSError, ValueError, UnicodeDecodeError) as error:
        problem = f"can't add it to the brief: {error}"
    return {"problem": problem} if problem else {}
