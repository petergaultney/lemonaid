"""The answer to a browser that asks for a kept attachment, as `attachments/<id>/<name>`.

An uploaded file is whatever its sender made it, so only kinds that run nothing are shown in the
browser, under the type its name says rather than the one the upload claimed. Any other file is
a download.
"""

import typing as ty
import urllib.parse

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


def get(path: str) -> Answer | None:
    """*path* is the request's, percent-encoded, without its leading slash. None for anything
    but a kept file under its own name."""
    found_id, _, name = path.removeprefix(PREFIX).partition("/")
    attached = attachments.kept(found_id)
    if attached is None or urllib.parse.unquote(name) != attached.name:
        return None

    kind = _SHOWN.get(attached.path.suffix.lower(), "")
    disposition = "inline" if kind else "attachment"
    return Answer(
        attached.path.read_bytes(),
        {
            "Content-Type": kind or "application/octet-stream",
            "Content-Disposition": f'{disposition}; filename="{attached.name}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": _SANDBOX,
        },
    )
