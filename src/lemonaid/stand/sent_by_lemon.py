"""The files a lemon sent its user, which a page links as `lemon-files/<channel>/<call>/<n>/<name>`.

Only a path the lemon's own conversation records as sent can be asked for: the link names the
call and the file's place in it, never a path.
"""

import urllib.parse
from collections import abc
from pathlib import Path

from .. import conversation

PREFIX = "lemon-files/"
MAX_BYTES = 50 * 1024 * 1024


def url(channel: str, call: str, position: int, name: str) -> str:
    return f"{PREFIX}{urllib.parse.quote(channel, safe='')}/{urllib.parse.quote(call, safe='')}/{position}/{urllib.parse.quote(name)}"


def asked(path: str) -> tuple[str, str, int, str] | None:
    """The (channel, call, position, name) a request path for a lemon's file names."""
    parts = path.removeprefix(PREFIX).split("/")
    if len(parts) != 4 or not parts[2].isdecimal():
        return None

    channel, call, name = (urllib.parse.unquote(parts[at]) for at in (0, 1, 3))
    return channel, call, int(parts[2]), name


def found(
    entries: abc.Iterable[conversation.entry.Entry], call: str, position: int, name: str
) -> Path | None:
    """The file *position* of the call *call* sent, when it has that *name* and still exists."""
    for each in entries:
        if each.call != call or not call:
            continue

        if position >= len(each.given):
            return None

        path = Path(each.given[position])
        return path if path.name == name and path.is_file() else None

    return None
