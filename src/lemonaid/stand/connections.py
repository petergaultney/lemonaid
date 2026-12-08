"""A log of each connection's life, to place where a stalled request started: in the TLS
handshake, waiting for the request, or being answered. A connection closed at the serving
limit has no line here, since writing one would block the listener; the server's log says so. Every line carries
the connection's id, so one connection's lines read together in `web-grove-connections.jsonl`."""

import http.server
import itertools
import time
import urllib.parse

from ..log import get_logger
from . import notes

_log = get_logger("stand")
_ids = itertools.count(1)


def new_id() -> int:
    return next(_ids)


def note(connection: int, event: str, client: str, **detail: object) -> None:
    try:
        notes.write(
            {"kind": "conn", "conn": connection, "event": event, **detail},
            client,
            notes.CONNECTIONS,
        )
    except OSError as error:  # a full disk mustn't cost a connection its answer
        _log.warning("can't write the connection log: %s", error)


def _route(target: str) -> str:
    """The request target without its query, and without what follows `p/`, where a page's access token is."""
    segments = urllib.parse.urlsplit(target).path.split("/")
    return (
        "/".join(segments[: segments.index("p") + 1] + ["*"])
        if "p" in segments
        else "/".join(segments)
    )


def _ms(since: float) -> int:
    return round((time.monotonic() - since) * 1000)


class Traced(http.server.BaseHTTPRequestHandler):
    """Notes each request's wait for its first line (all of a kept-alive connection's idle time
    counts), its parse, and the handler's exit, `returned` false when it raised. A stream's
    handler exits when the stream ends."""

    _idle_from = 0.0
    _parsed_at: float | None = None

    def _trace(self, event: str, **detail: object) -> None:
        connection = getattr(self.server, "connection_id", lambda _: 0)(self.connection)
        note(connection, event, self.client_address[0], **detail)

    def setup(self) -> None:
        super().setup()
        self._idle_from = time.monotonic()

    def parse_request(self) -> bool:
        parsed = super().parse_request()
        self._parsed_at = time.monotonic()
        self._trace(
            "request",
            method=self.command,
            route=_route(self.path),
            waited_ms=_ms(self._idle_from),
            ok=parsed,
        )
        return parsed

    def handle_one_request(self) -> None:
        self._parsed_at = None
        returned = False
        try:
            super().handle_one_request()
            returned = True
        finally:
            if self._parsed_at is not None:
                self._trace(
                    "response",
                    method=self.command,
                    route=_route(self.path),
                    ms=_ms(self._parsed_at),
                    returned=returned,
                )
            self._idle_from = time.monotonic()
