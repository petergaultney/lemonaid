"""A reply to a comment thread that a document plugin reports, or its resolving, written by that
plugin."""

import typing as ty
from collections import abc
from pathlib import Path

from ..doc_plugins import document, write
from ..plugins import running
from ..plugins.command import Plugin
from . import note_threads


def resolves(sent: ty.Mapping[str, ty.Any]) -> bool:
    return bool(sent.get("thread")) and sent.get("resolve") is True


def unsaid(sent: ty.Mapping[str, ty.Any]) -> bool:
    """Whether *sent* has no comment where it needs one."""
    body = sent.get("body")
    return not resolves(sent) and not (isinstance(body, str) and body.strip())


def found(
    plugins: abc.Sequence[Plugin], path: Path, text: str, sent: ty.Mapping[str, ty.Any]
) -> tuple[Plugin, str]:
    """The plugin that reports the `thread` of *sent*, an id as the page has it
    (note_threads.for_page), in *text* now, and its key for it."""
    matches = [
        (plugin, t)
        for plugin, reading in zip(plugins, document.threads(plugins, path, text, ()), strict=True)
        for t in reading.reading.threads
        if note_threads.thread_id(reading.plugin, t.key) == sent["thread"]
    ]
    if len(matches) != 1:
        raise ValueError("that thread isn't in the file as it is now: open it again")

    [(plugin, thread)] = matches
    if resolves(sent) and not thread.resolvable:
        raise ValueError("that thread can't be resolved here")

    return plugin, thread.key


def reply(
    plugin: Plugin,
    key: str,
    path: Path,
    text: str,
    signed: str,
    sent: ty.Mapping[str, ty.Any],
    at: str,
    checked: abc.Sequence[tuple[str, str]] = (),
) -> str | None:
    """*text* with *plugin*'s thread *key* resolved when *sent*, the browser's, says `resolve`, else
    with its `body` as a reply there; None if the plugin wrote it itself.
    *checked* names the file the caller checked (write.comment)."""
    try:
        if resolves(sent):
            return write.comment(plugin, path, text, signed, write.Resolves(key), "", at, checked)

        return write.comment(plugin, path, text, signed, key, sent["body"], at, checked)
    except running.Refused as error:
        if str(error) == write.UNKNOWN:
            raise running.Failed(
                f"{plugin.name} doesn't write comments: reply in Obsidian"
            ) from error
        raise running.Failed(f"{plugin.name}: {error}") from error
