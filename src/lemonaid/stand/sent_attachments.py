"""Which kept files the messages of a conversation sent, for the page to link.

A lemon given files by their paths records the paths (`attachments.as_text`). A harness given the
files themselves records their names and the key of the send, which each file was noted with.
"""

import re
from collections import abc

from .. import conversation
from . import attachments

_ID_IN_PATH = re.compile(f"/({attachments.ID_SHAPE})/")


def _named_in(text: str) -> list[str]:
    """The ids of the files still kept among those whose paths *text* gives."""
    return [each for each in _ID_IN_PATH.findall(text) if attachments.kept(each) is not None]


def of(entries: abc.Iterable[conversation.entry.Entry]) -> tuple[list[dict], list[str]]:
    """Each entry as the page takes it, and the ids of the kept files the entries sent. A file
    recorded by name and size gains its id, or "", as (name, bytes, id)."""
    shown, kept = [], []
    for each in entries:
        sent = attachments.sent_with(each.send) if each.files else {}
        ids = [
            found.id if (found := sent.get(at)) and found.name == name else ""
            for at, (name, _) in enumerate(each.files)
        ]
        kept += [*_named_in(each.text), *filter(None, ids)]
        files = [(*file, found) for file, found in zip(each.files, ids, strict=True)]
        shown.append(each._asdict() | {"files": files})
    return shown, kept
