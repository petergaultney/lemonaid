"""Writing a reply or a new comment into a document, signed as the lemon that runs it.

The signer comes from lemonaid's host commands, never from the caller: a lemon with a brief
signs with its Brief-ID's name and uses the Brief-ID as `authorId`; a lemon lemonaid finds
without a brief signs with its harness's name. A caller lemonaid can't identify is refused.
"""

import json
import os
import re
import shlex
import subprocess
from pathlib import Path

from . import threads

_ROLES = ("Author", "Reviewer", "Parent", "Lead")
_SLUG = re.compile(r"[a-z0-9-]+")


class Refused(Exception):
    pass


def _lemonaid(*args: str) -> subprocess.CompletedProcess[str]:
    argv = [*shlex.split(os.environ.get("LEMONAID") or "lemonaid"), *args]
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(f"cannot ask lemonaid who you are ({argv[0]}): {error}") from error


def _name(brief_id: str) -> str:
    """The name half of *brief_id*, spaced: `Filmy Boy` for `FilmyBoy.plan` or `plan.FilmyBoy`."""
    first, _, rest = brief_id.partition(".")
    last = brief_id.rpartition(".")[2]
    name = next((n for n in (first, last) if rest and not _SLUG.fullmatch(n)), "")
    if not name:
        raise Refused(f"the Brief-ID {brief_id} has no name to sign with")

    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)


def _role(role: str, signature: str) -> str:
    """*role*, else the role the doc's signature names in either order (`X (Role)` or
    `Role (X)`), else Author. Only the role is taken from the signature: its name may be
    anything the brief's watch line says."""
    words = re.findall(r"[A-Za-z]+", signature)
    named = [w for w in (words[-1:] + words[:1]) if w in _ROLES] if "(" in signature else []
    chosen = role or next(iter(named), "Author")
    if chosen not in _ROLES:
        raise Refused(f"{chosen!r} is not a role; use one of {', '.join(_ROLES)}")

    return chosen


def signer(doc: Path, role: str) -> tuple[str, str]:
    """(author, authorId) for the lemon running this command."""
    found = json.loads(_lemonaid("brief", "id", "--self", "--json").stdout or "{}")
    if brief_id := found.get("lemon_id"):
        signed = _lemonaid("watch", "doc", "--signature", str(doc))
        if signed.returncode != 0:
            raise Refused(signed.stdout.strip() or signed.stderr.strip())

        return f"{_name(brief_id)} ({_role(role, signed.stdout)})", brief_id

    if channel := found.get("channel"):
        return channel.partition(":")[0].capitalize(), channel

    raise Refused(
        f"lemonaid can't tell which lemon you are: {found.get('error') or 'no answer'}."
        " Not signing under any other name."
    )


def block(author: str, author_id: str, text: str) -> str:
    if '"' in author + author_id:
        raise Refused(f"a signature can't hold a double quote: {author!r} {author_id!r}")

    if "<<}}" in text or not text.strip():
        raise Refused("a comment must be non-empty and can't contain <<}}")

    return f'{{{{authorId="{author_id}" author="{author}">>{text.strip()}<<}}}}'


def _write(doc: Path, before: str, after: str) -> None:
    """Write *after* only if *doc* still holds *before*, since a person may be typing in it."""
    if doc.read_text() != before:
        raise Refused(f"{doc} changed while the comment was being written; run it again")

    doc.write_text(after)


def reply(doc: Path, key: str, comment: str) -> None:
    text = doc.read_text()
    found = [m for m in threads.matches(text) if threads.key(m.group(0)) == key]
    if not found:
        waiting = "".join(f"\n  {threads.key(t)}  {threads.gist(t)}" for t in threads.threads(text))
        raise Refused(f"no thread {key} in {doc}; it changed since. Its threads now:{waiting}")

    end = found[0].end()
    _write(doc, text, text[:end] + comment + text[end:])


def comment(doc: Path, anchor: str, comment: str) -> None:
    """*doc* with *anchor*, which occurs once outside code and comments, highlighted and
    *comment* (a block) after it."""
    if not anchor.strip() or any(mark in anchor for mark in ("{==", "==}", "{{", "}}")):
        raise Refused(f"can't highlight {anchor!r}; give plain text from the document")

    text = doc.read_text()
    taken = [m.span() for m in threads.matches(text)]
    places = [
        m.start()
        for m in re.finditer(re.escape(anchor), text)
        if not threads.in_code(text, m.start()) and not any(s <= m.start() < e for s, e in taken)
    ]
    if len(places) != 1:
        raise Refused(
            f"{anchor!r} occurs {len(places)} times in {doc} outside code and comments;"
            " give text that occurs exactly once"
        )

    at = places[0]
    _write(doc, text, f"{text[:at]}{{=={anchor}==}}{comment}{text[at + len(anchor) :]}")
