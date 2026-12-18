"""A person's comment on a vault note the stand serves, written into the note by a document plugin.

When a comment arrives, the stand checks again what it checked to show the note: that the brief
still links to it, and that the browser is one the owner paired, or that only the owner can reach
the stand. The comment is signed with the owner's configured name. It goes in only if the note
still holds exactly the text the person read, and the passage they selected is where the page found
it; otherwise the page keeps their draft and says what to do. The stand checks the note once more
and asks the plugin to write the comment itself; a plugin that doesn't answers with the new text,
and the stand writes it in place of the note, walking from the vault root again and checking the
note once more just before the rename.
"""

import os
import stat
import threading
import typing as ty
from collections import abc
from pathlib import Path

from ..doc_plugins import document, write
from ..plugins import running
from ..plugins.command import Plugin
from ..watch import subscriptions
from . import note_spans, note_threads, vault_notes

_lock = threading.Lock()  # one comment written at a time


def author(owner: str, confirmed: object) -> str | None:
    """The name to sign with: *owner*, the configured name the stand gives a browser it trusts as
    its owner ("" for any other), when it is the name the person confirmed."""
    return owner if owner and confirmed == owner else None


def watched(brief: str, path: Path, roots: tuple[Path, ...]) -> bool:
    """Whether *brief* watches the document at *path*, so its lemon wakes for a comment there."""
    target = (str(path.resolve()),)
    return any(
        s.kind == "doc" and s.target == target
        for s in subscriptions.read(brief, Path.home(), vaults=roots)
    )


class _Found(ty.NamedTuple):
    folder: int  # the caller closes it
    text: str
    identity: tuple[int, int, int]  # the folder's device and inode, and the file's inode


def _found(root: Path, file: str) -> _Found:
    """The note *file* under *root* as it is now, walked from *root* again."""
    at = vault_notes.folder(root, file)
    try:
        name = file.rsplit("/", 1)[-1]
        read = vault_notes.opened(at, name)
        where = os.fstat(at)
        inode = os.stat(name, dir_fd=at, follow_symlinks=False).st_ino
        return _Found(at, read.text, (where.st_dev, where.st_ino, inode))
    except BaseException:
        os.close(at)
        raise


def _unchanged(root: Path, file: str, was: _Found) -> None:
    """Raises ValueError unless *file* under *root* is still the same file, in the same folder, with
    the same text as *was*."""
    now = _found(root, file)
    os.close(now.folder)
    if now.identity != was.identity or now.text != was.text:
        raise ValueError("the note changed while the comment was being added")


def _replace(root: Path, file: str, was: _Found, text: str) -> None:
    """*text* in place of the note *file*, which *was* found unchanged; the new file is staged
    beside it and renamed over it only after a last check."""
    name = file.rsplit("/", 1)[-1]
    mode = stat.S_IMODE(os.stat(name, dir_fd=was.folder, follow_symlinks=False).st_mode)
    staged = f".{name}.lemonaid-{os.getpid()}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(staged, flags, mode, dir_fd=was.folder)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(text.encode("utf-8"))
            out.flush()
            os.fsync(out.fileno())
        _unchanged(root, file, was)
        os.replace(staged, name, src_dir_fd=was.folder, dst_dir_fd=was.folder)
    except BaseException:
        os.unlink(staged, dir_fd=was.folder)
        raise


def _write(root: Path, file: str, read: _Found, text: str | None) -> None:
    """*text*, a plugin's answer, in place of the note, unless the plugin wrote it itself (None)."""
    if text is None:
        return

    _unchanged(root, file, read)
    _replace(root, file, read, text)


def _thread(
    plugins: abc.Sequence[Plugin], path: Path, text: str, thread: object
) -> tuple[Plugin, str]:
    """The plugin that reports *thread*, a thread id as the page has it (note_threads.for_page),
    in *text* now, and its key for it."""
    found = [
        (plugin, t.key)
        for plugin, reading in zip(plugins, document.threads(plugins, path, text, ()), strict=True)
        for t in reading.reading.threads
        if note_threads.thread_id(reading.plugin, t.key) == thread
    ]
    if len(found) != 1:
        raise ValueError("that thread isn't in the note as it is now: open it again")

    return found[0]


def _reply(
    plugin: Plugin, key: str, path: Path, text: str, signed: str, body: str, at: str
) -> str | None:
    """*text* with a reply in *plugin*'s thread *key*; None if the plugin wrote it itself."""
    try:
        return write.comment(plugin, path, text, signed, key, body, at)
    except running.Refused as error:
        if str(error) == write.UNKNOWN:
            raise running.Failed(
                f"{plugin.name} doesn't write comments: reply in Obsidian"
            ) from error
        raise running.Failed(f"{plugin.name}: {error}") from error


def _added(
    root: Path,
    note: vault_notes.Note,
    plugins: abc.Sequence[Plugin],
    signed: str,
    sent: dict,
    at: str,
) -> str:
    """Why the comment didn't go in, or ""."""
    read = _found(root, note.file)
    try:
        if vault_notes.digest(read.text) != sent.get("digest"):
            return "the note changed since you opened it: open it again and select the passage"

        path = root / note.file
        if thread := sent.get("thread"):
            plugin, key = _thread(plugins, path, read.text, thread)
            _unchanged(root, note.file, read)
            _write(
                root,
                note.file,
                read,
                _reply(plugin, key, path, read.text, signed, sent["body"], at),
            )
            return ""

        shown = document.body(plugins, path, read.text)
        where = note_spans.in_file(
            read.text,
            read.text if shown is None else shown,
            str(sent.get("quote", "")),
            sent.get("start"),
            sent.get("end"),
            (lambda t: t) if shown is None else (lambda t: document.body(plugins, path, t)),
        )
        if isinstance(where, str):
            return where

        _unchanged(root, note.file, read)
        _write(
            root,
            note.file,
            read,
            write.by_first(plugins, path, read.text, signed, where, sent["body"], at),
        )
        return ""
    finally:
        os.close(read.folder)


def add(
    channel: str,
    sent: dict,
    roots: tuple[Path, ...],
    plugins: abc.Sequence[Plugin],
    owner: str,
    at: str,
) -> dict:
    """*sent* is the browser's: `vault` and `file`, the `digest` of the note's text it read, the
    `quote` selected and its `start` and `end` in the text it showed, or for a reply the `thread` it
    answers, the comment's `body`, and the name it `confirmed` the comment is from. *plugins* take comments out of a note's text as the page
    shows it, and the first with a `comment` operation writes this one. *owner* is the name to sign with (`author`), and *at* is the time now."""
    asked = vault_notes.note(sent.get("vault"), sent.get("file"))
    root = vault_notes.root_of(asked.vault, roots) if asked else None
    if asked is None or root is None or asked not in vault_notes.of_brief(channel, roots):
        return {"problem": vault_notes.NOT_LINKED}

    signed = author(owner, sent.get("confirmed"))
    if signed is None:
        return {
            "problem": "only the stand's owner can comment on a vault note, from a paired browser"
        }
    if not isinstance(sent.get("body"), str) or not sent["body"].strip():
        return {"problem": "write the comment first"}

    try:
        with _lock:
            problem = _added(root, asked, plugins, signed, sent, at)
    except write.Unconfirmed as error:
        problem = (
            f"the comment may or may not be in the note ({error}): open the note, or the editor"
            " that has it open, before you send it again"
        )
    except running.Failed as error:
        problem = f"the comment wasn't added: {error}"
    except (OSError, ValueError, UnicodeDecodeError) as error:
        problem = f"can't add it to the note: {error}"
    if problem:
        return {"problem": problem}

    return {"watched": watched(vault_notes.brief_text(channel), root / asked.file, roots)}
