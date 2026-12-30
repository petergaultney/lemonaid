"""Which addresses are a connected grove's, and which its window may go to."""

import urllib.parse
from collections import abc

from ...remote_groves.connections import Connection

_PORTS = {"https": 443, "http": 80}


def address(url: str) -> tuple[str, str, int]:
    """*url*'s scheme, host and port, the usual port when it names none."""
    parts = urllib.parse.urlsplit(url)
    return parts.scheme, parts.hostname or "", parts.port or _PORTS.get(parts.scheme, 0)


def of(url: str, among: abc.Iterable[Connection]) -> Connection | None:
    """The connection *url* is a page of, if any."""
    try:
        at = address(url)
    except ValueError:
        return None

    return next((c for c in among if address(c.url) == at), None)


def stays(url: str, main_frame: bool, connection: Connection) -> bool:
    """Whether a page of *connection* may go to *url* in its window. Cookies ignore ports, so no
    other server on its host may be asked there, in a frame either."""
    if url.startswith("about:"):
        return True

    try:
        at, home = address(url), address(connection.url)
    except ValueError:
        return False

    return at == home or (not main_frame and at[1] != home[1])
