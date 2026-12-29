"""Which kept files the messages of a conversation sent, for the page to link.

A lemon given files by their paths records the paths (`attachments.as_text`,
`attachments.in_folder`). OpenClaw, given the files themselves, records their names and the key of
the send, which each file was noted with.
"""

import re
from collections import abc
from pathlib import Path

from .. import conversation
from . import attachments, sent_by_lemon

_ID_IN_PATH = re.compile(f"(?:/|- )({attachments.ID_SHAPE})/")


def _named_in(text: str) -> list[str]:
    """The ids of the files still kept among those whose paths *text* gives."""
    return [each for each in _ID_IN_PATH.findall(text) if attachments.kept(each) is not None]


def _given(channel: str, each: conversation.entry.Entry) -> list[tuple[str, int, str, str]]:
    """The files the lemon sent with *each*, as (name, bytes, "", link). A file that has gone has
    no link, and its size is -1; one over the serving limit has none either, and size -2."""
    out = []
    for at, path in enumerate(map(Path, each.given)):
        try:
            size = path.stat().st_size
        except OSError:
            out.append((path.name, -1, "", ""))
            continue

        if size > sent_by_lemon.MAX_BYTES:
            out.append((path.name, -2, "", ""))
            continue

        out.append((path.name, size, "", sent_by_lemon.url(channel, each.call, at, path.name)))
    return out


def of(
    channel: str, entries: abc.Iterable[conversation.entry.Entry]
) -> tuple[list[dict], list[str]]:
    """Each entry as the page takes it, and the ids of the kept files the entries sent. A file
    recorded by name and size gains its id, or "", as (name, bytes, id)."""
    shown, kept = [], []
    for each in entries:
        if each.given:
            shown.append(each._asdict() | {"files": _given(channel, each)})
            continue

        sent = attachments.sent_with(each.send) if each.files else {}
        ids = [
            found.id if (found := sent.get(at)) and found.name == name else ""
            for at, (name, _) in enumerate(each.files)
        ]
        kept += [*_named_in(each.text), *filter(None, ids)]
        files = [(*file, found) for file, found in zip(each.files, ids, strict=True)]
        shown.append(each._asdict() | {"files": files})
    return shown, kept
