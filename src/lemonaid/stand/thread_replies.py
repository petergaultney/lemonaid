"""A reply to a comment thread that a document plugin reports, written by that plugin."""

from collections import abc
from pathlib import Path

from ..doc_plugins import document, write
from ..plugins import running
from ..plugins.command import Plugin
from . import note_threads


def found(
    plugins: abc.Sequence[Plugin], path: Path, text: str, thread: object
) -> tuple[Plugin, str]:
    """The plugin that reports *thread*, a thread id as the page has it (note_threads.for_page),
    in *text* now, and its key for it."""
    matches = [
        (plugin, t.key)
        for plugin, reading in zip(plugins, document.threads(plugins, path, text, ()), strict=True)
        for t in reading.reading.threads
        if note_threads.thread_id(reading.plugin, t.key) == thread
    ]
    if len(matches) != 1:
        raise ValueError("that thread isn't in the file as it is now: open it again")

    return matches[0]


def reply(
    plugin: Plugin,
    key: str,
    path: Path,
    text: str,
    signed: str,
    body: str,
    at: str,
    checked: abc.Sequence[tuple[str, str]] = (),
) -> str | None:
    """*text* with a reply in *plugin*'s thread *key*; None if the plugin wrote it itself.
    *checked* names the file the caller checked (write.comment)."""
    try:
        return write.comment(plugin, path, text, signed, key, body, at, checked)
    except running.Refused as error:
        if str(error) == write.UNKNOWN:
            raise running.Failed(
                f"{plugin.name} doesn't write comments: reply in Obsidian"
            ) from error
        raise running.Failed(f"{plugin.name}: {error}") from error
