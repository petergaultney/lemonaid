"""The answer to a browser that asks for a kept attachment, as `attachments/<id>/<name>`.

An uploaded file is whatever its sender made it, so only kinds that run nothing are shown in the
browser, under the type its name says rather than the one the upload claimed. Any other file is
a download.
"""

import re
import typing as ty
import urllib.parse
from pathlib import Path

from . import attachments

PREFIX = "attachments/"
_SHOWN = {
    ".gif": "image/gif",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
    ".webp": "image/webp",
}
_SANDBOX = "default-src 'none'; sandbox"


class Answer(ty.NamedTuple):
    content: bytes
    headers: dict[str, str]


def _disposition(kind: str, name: str) -> str:
    """*name* in a header: an ASCII fallback, and the whole name percent-encoded for those that
    read it."""
    plain = re.sub(r'[^\x20-\x7e]|["\\;]', "_", name)
    return f"{kind}; filename=\"{plain}\"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}"


def get(path: str) -> Answer | None:
    """*path* is the request's, percent-encoded, without its leading slash. None for anything
    but a kept file under its own name."""
    found_id, _, name = path.removeprefix(PREFIX).partition("/")
    attached = attachments.kept(found_id)
    if attached is None or urllib.parse.unquote(name) != attached.name:
        return None

    return of_file(attached.path)


def of_file(path: Path, limit: int = 0) -> Answer | None:
    """*path* as a browser is given it: shown if its kind runs nothing, otherwise a download.
    None when it is more than *limit* bytes, if one is given."""
    with path.open("rb") as f:
        content = f.read(limit + 1 if limit else -1)
    if limit and len(content) > limit:
        return None

    kind = _SHOWN.get(path.suffix.lower(), "")
    disposition = "inline" if kind else "attachment"
    return Answer(
        content,
        {
            "Content-Type": kind or "application/octet-stream",
            "Content-Disposition": _disposition(disposition, path.name),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": _SANDBOX,
        },
    )
