"""The files lemons sent their user with `send-file`, one JSON line each, per lemon.

Each file is kept as an upload is (`stand.attachments`) and noted with the key of its send, so the
page finds it the way it finds a file the user sent.
"""

import datetime
import json
import re
import uuid
from collections import abc
from pathlib import Path

from .. import conversation
from ..stand import attachments


def _file(channel: str) -> Path:
    return (
        attachments.state_dir() / "sent-files" / f"{re.sub(r'[^A-Za-z0-9._-]', '_', channel)}.jsonl"
    )


def record(channel: str, caption: str, files: abc.Sequence[attachments.Attached]) -> None:
    key = str(uuid.uuid4())
    for position, each in enumerate(files):
        each.sent(key, position)

    line = {
        "at": datetime.datetime.now(datetime.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
        "caption": caption,
        "key": key,
        "files": [[each.name, each.path.stat().st_size] for each in files],
    }
    path = _file(channel)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(line) + "\n")


def mark(channel: str) -> str:
    """Changes whenever a send is recorded."""
    try:
        return str(_file(channel).stat().st_mtime_ns)
    except OSError:
        return ""


def _read(channel: str) -> abc.Iterator[conversation.entry.Entry]:
    try:
        lines = _file(channel).read_text().splitlines()
    except OSError:
        return

    for line in lines:
        try:
            sent = json.loads(line)
            yield conversation.entry.Entry(
                conversation.entry.LEMON,
                str(sent["caption"]),
                str(sent["at"]),
                files=tuple((str(name), int(size)) for name, size in sent["files"]),
                send=str(sent["key"]),
            )
        except (ValueError, KeyError, TypeError):
            continue


def merged(channel: str, entries: list[conversation.entry.Entry]) -> list[conversation.entry.Entry]:
    """*entries* with the lemon's sends among them by time, those older than the first dropped."""
    first = next((each.at for each in entries if each.at), "")
    out = list(entries)
    for sent in _read(channel):
        if sent.at < first:
            continue

        at = next((i for i, each in enumerate(out) if each.at and each.at > sent.at), len(out))
        out.insert(at, sent)
    return out
