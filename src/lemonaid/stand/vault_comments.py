"""A person's comment on a vault note the stand serves, written into the note by a document plugin.

When a comment arrives, the stand checks again what it checked to show the note: that the brief
still links to it, and that the browser is one the owner paired, or that only the owner can reach
the stand. The comment is signed with the owner's configured name. The page sends the text it
showed with the passage's place in it, so a note that changed while the person read or wrote still
takes the comment where that passage is now (`note_rebase`), once the page has checked that it shows
there; when it is gone, or can't be told from another copy, the page keeps their draft and says so. A reply goes in while its thread is as the person read it. The stand checks the note once more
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
from . import note_rebase, note_spans, thread_replies, vault_notes

lock = threading.Lock()  # one write to a note at a time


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


class Found(ty.NamedTuple):
    folder: int  # the caller closes it
    text: str
    identity: tuple[
        int, int, int, int
    ]  # the folder's device and inode, the file's device and inode


def found(root: Path, file: str) -> Found:
    """The note *file* under *root* as it is now, walked from *root* again."""
    at = vault_notes.folder(root, file)
    try:
        name = file.rsplit("/", 1)[-1]
        read = vault_notes.opened(at, name)
        where = os.fstat(at)
        return Found(at, read.text, (where.st_dev, where.st_ino, *read.file))
    except BaseException:
        os.close(at)
        raise


def unchanged(root: Path, file: str, was: Found) -> None:
    """Raises ValueError unless *file* under *root* is still the same file, in the same folder, with
    the same text as *was*."""
    now = found(root, file)
    os.close(now.folder)
    if now.identity != was.identity or now.text != was.text:
        raise ValueError("the note changed while the comment was being added")


def replace(root: Path, file: str, was: Found, text: str) -> None:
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
        unchanged(root, file, was)
        os.replace(staged, name, src_dir_fd=was.folder, dst_dir_fd=was.folder)
    except BaseException:
        os.unlink(staged, dir_fd=was.folder)
        raise


def _checked(root: Path, read: Found) -> tuple[tuple[str, str], ...]:
    """What names the note the stand checked, for a plugin that writes it (`write-comment` in
    docs/doc-plugins.md)."""
    return (
        ("device", str(read.identity[2])),
        ("inode", str(read.identity[3])),
        ("within", str(root)),
    )


def _write(root: Path, file: str, read: Found, text: str | None) -> None:
    """*text*, a plugin's answer, in place of the note, unless the plugin wrote it itself (None)."""
    if text is None:
        return

    unchanged(root, file, read)
    replace(root, file, read, text)


class _Moved(ty.NamedTuple):
    """Where the passage seems to be in a note that isn't the one the person read. The page checks
    that it shows the words they selected there, which only it can, and sends the comment again."""

    digest: str
    read: str
    start: int
    end: int


def _selected(sent: dict, text: str, shown: str) -> tuple[int, int] | _Moved | str:
    """The span of *shown*, the note as the page would show it now, that the person selected in the
    text *sent* says they read; or why there is none. *text* is the note's file."""
    start, end, read = sent.get("start"), sent.get("end"), sent.get("read")
    if not isinstance(start, int) or not isinstance(end, int) or not isinstance(read, str):
        return note_spans.UNMAPPED

    if read == shown:
        return start, end

    if not 0 <= start < end <= len(read):
        return note_spans.UNMAPPED

    found = note_rebase.moved(read, shown, start, end)
    return _Moved(vault_notes.digest(text), shown, *found) if found else note_rebase.CHANGED


def _added(
    root: Path,
    note: vault_notes.Note,
    plugins: abc.Sequence[Plugin],
    signed: str,
    sent: dict,
    at: str,
) -> _Moved | str:
    """Why the comment didn't go in, or ""."""
    read = found(root, note.file)
    try:
        path = root / note.file
        if thread := sent.get("thread"):
            plugin, key = thread_replies.found(plugins, path, read.text, thread)
            unchanged(root, note.file, read)
            _write(
                root,
                note.file,
                read,
                thread_replies.reply(
                    plugin, key, path, read.text, signed, sent["body"], at, _checked(root, read)
                ),
            )
            return ""

        shown = document.body(plugins, path, read.text)
        now = read.text if shown is None else shown
        selected = _selected(sent, read.text, now)
        if isinstance(selected, str | _Moved):
            return selected

        where = note_spans.in_file(
            read.text,
            now,
            *selected,
            (lambda t: t) if shown is None else (lambda t: document.body(plugins, path, t)),
        )
        if isinstance(where, str):
            return where

        unchanged(root, note.file, read)
        _write(
            root,
            note.file,
            read,
            write.by_first(
                plugins, path, read.text, signed, where, sent["body"], at, _checked(root, read)
            ),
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
    """*sent* is the browser's: `vault` and `file`, the text of the note it showed
    (`read`), the `start` and `end` in that of the passage selected, or for a reply the `thread` it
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
        with lock:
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
    if isinstance(problem, _Moved):
        return {"moved": problem._asdict()}
    if problem:
        return {"problem": problem}

    return {"watched": watched(vault_notes.brief_text(channel), root / asked.file, roots)}
