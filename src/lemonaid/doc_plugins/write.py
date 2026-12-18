"""Asking a plugin to add a person's comment to a document (`comment` in docs/doc-plugins.md).

A plugin that refuses a comment, such as one whose range isn't in the text, keeps running, so
writes run in a process of their own, apart from the reads that a refusal closes. Nothing is
kept: each comment is new.
"""

from collections import abc
from pathlib import Path

from ..plugins import processes, running
from ..plugins.command import Plugin
from . import run

_KIND = processes.Kind(run.HELLO, run.TIMEOUT, "doc plugin")
UNKNOWN = "unknown operation comment"  # what a plugin without `comment` answers


def comment(
    plugin: Plugin,
    path: Path,
    text: str,
    author: str,
    where: tuple[int, int] | str,
    body: str,
    at: str,
) -> str:
    """*text*, the document at *path*, with *author*'s comment in it: on the characters
    `text[start:end]` for a range, or as a reply to the comment with that id for a string.
    Raises plugins.running.Failed with the plugin's reason."""
    anchor = (
        [("start", str(where[0])), ("end", str(where[1]))]
        if isinstance(where, tuple)
        else [("re", where)]
    )
    return processes.ask(
        processes.Launch(_KIND, plugin),
        f"comment {path}",
        [
            ("author", author),
            *anchor,
            ("at", at),
            *(("body", line) for line in body.replace("\r\n", "\n").split("\n")),
        ],
        text,
    )


def by_first(
    plugins: abc.Sequence[Plugin],
    path: Path,
    text: str,
    author: str,
    where: tuple[int, int] | str,
    body: str,
    at: str,
) -> str:
    """`comment`, asked of each of *plugins* in turn until one does not answer that it has no
    `comment` operation. Raises plugins.running.Failed when none has it, or with the name and
    reason of the first that does, or that fails."""
    for plugin in plugins:
        try:
            return comment(plugin, path, text, author, where, body, at)
        except running.Refused as error:
            if str(error) != UNKNOWN:
                raise running.Failed(f"{plugin.name}: {error}") from error
        except running.Failed as error:
            raise running.Failed(
                f"{plugin.name} {error} (a version without comment support can do this)"
            ) from error

    raise running.Failed("no document plugin here writes comments")
