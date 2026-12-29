"""Asking another grove's stand for its grove, as a paired browser's page does.

A redirect is never followed, so the cookie goes only to the stand that gave it.
"""

import contextlib
import http.client
import http.cookies
import json
import ssl
import urllib.parse
from collections import abc
from typing import Any

from ..stand.pairing import gate
from .connections import Connection

_ANSWER_SECONDS = 15.0
_QUIET_SECONDS = (
    45.0  # the stand's stream says something every 15 s, so a longer quiet is a lost one
)
_MOST_BYTES = 64 * 1024 * 1024


class Refused(Exception):
    """The stand can't be reached or won't answer; the message says why."""


class Unpaired(Refused):
    """The stand answers paired browsers only, and we are not one, or no longer."""


class Untrusted(Refused):
    """The stand's certificate doesn't check out."""


def trusting(ca: str) -> ssl.SSLContext:
    """Trusts the authority *ca* alone, in PEM, or this machine's usual ones for ""; ssl.SSLError
    when it isn't one."""
    return ssl.create_default_context(cadata=ca or None)


def _link(connection: Connection, timeout: float) -> http.client.HTTPConnection:
    parts = urllib.parse.urlsplit(connection.url)
    if parts.scheme == "https":
        return http.client.HTTPSConnection(
            parts.netloc, timeout=timeout, context=trusting(connection.ca)
        )

    return http.client.HTTPConnection(parts.netloc, timeout=timeout)


@contextlib.contextmanager
def _asked(
    connection: Connection, method: str, path: str, body: bytes | None, timeout: float
) -> abc.Iterator[http.client.HTTPResponse]:
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if connection.cookie:
        headers["Cookie"] = f"{gate.COOKIE}={connection.cookie}"
    link = _link(connection, timeout)
    try:
        link.request(method, path, body, headers)
        response = link.getresponse()
        if response.status == 401:
            raise Unpaired("it answers paired browsers only")
        yield response
    except ssl.SSLCertVerificationError as error:
        raise Untrusted(f"its certificate can't be trusted: {error.verify_message}") from error
    except (OSError, http.client.HTTPException) as error:
        raise Refused(
            getattr(error, "strerror", "") or str(error) or type(error).__name__
        ) from error
    finally:
        link.close()


def _posted(connection: Connection, name: str, sent: object) -> tuple[Any, str]:
    """The stand's answer to call *name*, and the `Set-Cookie` that came with it."""
    body = json.dumps(sent).encode()
    with _asked(connection, "POST", f"/api/{name}", body, _ANSWER_SECONDS) as response:
        content = response.read(_MOST_BYTES)
        if response.status != 200:
            if connection.cookie:  # which what it says might repeat, and this is logged and shown
                raise Refused(f"it answered {response.status}")

            said = content[:200].decode(errors="replace").strip()
            raise Refused(f"it answered {response.status}: {said}")

        try:
            return json.loads(content), response.headers.get("Set-Cookie", "")
        except ValueError as error:
            raise Refused("it isn't a lemonaid stand") from error


def pair(url: str, code: str, ca: str = "") -> str:
    """The cookie the stand at *url* gives for the one-time *code*."""
    _, header = _posted(Connection("", url, "", ca=ca), "pair", {"code": code})
    jar = http.cookies.SimpleCookie(header)
    if gate.COOKIE not in jar:
        raise Refused("it gave no pairing cookie")

    return jar[gate.COOKIE].value


def grove(connection: Connection) -> dict[str, Any]:
    found, _ = _posted(connection, "data", [])
    if not isinstance(found, dict) or not isinstance(found.get("blocks"), list):
        raise Refused("it has no grove to show yet")

    return found


def signs(connection: Connection) -> abc.Iterator[None]:
    """Yields once any later change is sure to be told, then at each change and each sign that the
    stand is still there. Ends when the stand has no stream to spare or closes it."""
    with _asked(connection, "GET", "/api/changes", None, _QUIET_SECONDS) as response:
        if response.status == 204:
            yield
            return

        if response.status != 200:
            raise Refused(f"it answered {response.status}")

        while line := response.readline(65536):
            if line.startswith((b"retry:", b"data:", b":")):  # `retry` says it is listening
                yield
