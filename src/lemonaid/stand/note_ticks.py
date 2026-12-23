"""A task item (`- [ ]`) ticked or unticked in a vault note the stand serves.

The page counts the note's task items as it draws them and sends which one, its line, how many
there are, and the digest of the text it read. The stand writes the one character only when the
note still holds exactly that text and the file's own count and line agree with the page's, so a
page that counted differently, such as over a task line inside a code fence, changes nothing.
"""

import os
import re
from collections import abc
from pathlib import Path

from . import vault_comments, vault_notes

TASK = re.compile(r"^([ \t]*(?:[-*+]|\d+[.)])[ \t]+\[)[ xX](\](?=[ \t\r]|$))")


def _ticked(root: Path, file: str, sent: dict) -> str:
    """Why the box wasn't changed, or ""."""
    read = vault_comments.found(root, file)
    try:
        if vault_notes.digest(read.text) != sent.get("digest"):
            return "the note changed since you opened it: open it again"

        lines = read.text.split("\n")
        tasks = [at for at, line in enumerate(lines) if TASK.match(line)]
        n = sent.get("n")
        if sent.get("of") != len(tasks) or not isinstance(n, int) or not 0 <= n < len(tasks):
            return "can't tell which box that is in the note's file: tick it in Obsidian"

        if lines[tasks[n]] != sent.get("line"):
            return "that line isn't what the page showed: open the note again"

        lines[tasks[n]] = TASK.sub(
            rf"\g<1>{'x' if sent.get('checked') else ' '}\g<2>", lines[tasks[n]]
        )
        vault_comments.unchanged(root, file, read)
        vault_comments.replace(root, file, read, "\n".join(lines))
        return ""
    finally:
        os.close(read.folder)


def tick(channel: str, sent: dict, roots: abc.Collection[Path], owner: str) -> dict:
    """*sent* is the browser's: `vault` and `file`, the `digest` of the text it read, the task
    item's index `n` among its `of` task items and its `line`, whether it is now `checked`, and the
    name it `confirmed`. Answers `{}`, or `{"problem": ...}` with a sentence for the person."""
    asked = vault_notes.note(sent.get("vault"), sent.get("file"))
    root = vault_notes.root_of(asked.vault, roots) if asked else None
    if asked is None or root is None or asked not in vault_notes.of_brief(channel, roots):
        return {"problem": vault_notes.NOT_LINKED}

    if vault_comments.author(owner, sent.get("confirmed")) is None:
        return {"problem": "only the stand's owner can tick a box, from a paired browser"}

    try:
        with vault_comments.lock:
            problem = _ticked(root, asked.file, sent)
    except (OSError, ValueError, UnicodeDecodeError) as error:
        problem = f"can't change the note: {error}"
    return {"problem": problem} if problem else {}
