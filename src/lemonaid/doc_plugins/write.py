"""Asking a plugin to add a person's comment to a document, or resolve a thread in it (`write-comment` and `comment` in
docs/doc-plugins.md).

A plugin that refuses a comment, such as one whose range isn't in the text, keeps running, so
writes run in a process of their own, apart from the reads that a refusal closes. Nothing is
kept: each comment is new.
"""

import typing as ty
from collections import abc
from pathlib import Path

from ..plugins import processes, running
from ..plugins.command import Plugin
from . import run

_KIND = processes.Kind(run.HELLO, run.TIMEOUT, "doc plugin")
UNKNOWN = "unknown operation comment"  # what a plugin without `comment` answers
WROTE = "written"  # a plugin's whole answer to `write-comment` when it wrote the comment


class Resolves(ty.NamedTuple):
    """In place of where a comment goes: the key of a thread to resolve."""

    thread: str


Where = tuple[int, int] | str | Resolves


class Unconfirmed(running.Failed):
    """A plugin asked to write a comment failed without saying whether it had."""


def _ask(
    operation: str,
    plugin: Plugin,
    path: Path,
    text: str,
    author: str,
    where: Where,
    body: str,
    at: str,
    checked: abc.Sequence[tuple[str, str]],
) -> str:
    match where:
        case Resolves(thread):
            anchor = [("resolves", thread)]
        case str():
            anchor = [("re", where)]
        case (start, end):
            anchor = [("start", str(start)), ("end", str(end))]
    return processes.ask(
        processes.Launch(_KIND, plugin),
        f"{operation} {path}",
        [
            ("author", author),
            *anchor,
            *checked,
            ("at", at),
            *(("body", line) for line in body.replace("\r\n", "\n").split("\n") if body),
        ],
        text,
    )


def comment(
    plugin: Plugin,
    path: Path,
    text: str,
    author: str,
    where: Where,
    body: str,
    at: str,
    checked: abc.Sequence[tuple[str, str]] = (),
) -> str | None:
    """None once *plugin* has written *author*'s comment into the file at *path* itself, else
    *text*, that file's content, with the comment in it for lemonaid to write: on the characters
    `text[start:end]` for a range, or as a reply to the comment with that id for a string; or with the thread *where* `Resolves`
    resolved.
    *checked* are the fields that name the file the caller checked, sent only to a plugin that
    writes it (`write-comment`). Raises plugins.running.Failed with the plugin's reason."""
    try:
        if _ask("write-comment", plugin, path, text, author, where, body, at, checked) == WROTE:
            return None
    except running.Refused as error:
        if str(error) != "unknown operation write-comment":
            raise
    except running.Failed as error:
        raise Unconfirmed(f"{plugin.name} {error}") from error
    return _ask("comment", plugin, path, text, author, where, body, at, ())


def by_first(
    plugins: abc.Sequence[Plugin],
    path: Path,
    text: str,
    author: str,
    where: Where,
    body: str,
    at: str,
    checked: abc.Sequence[tuple[str, str]] = (),
) -> str | None:
    """`comment`, asked of each of *plugins* in turn until one does not answer that it has no
    `comment` operation. Raises plugins.running.Failed when none has it, or with the name and
    reason of the first that does, or that fails; Unconfirmed when the comment may be in the
    file."""
    for plugin in plugins:
        try:
            return comment(plugin, path, text, author, where, body, at, checked)
        except Unconfirmed:
            raise
        except running.Refused as error:
            if str(error) != UNKNOWN:
                raise running.Failed(f"{plugin.name}: {error}") from error
        except running.Failed as error:
            raise running.Failed(
                f"{plugin.name} {error} (a version without comment support can do this)"
            ) from error

    raise running.Failed("no document plugin here writes comments")
