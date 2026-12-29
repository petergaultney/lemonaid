"""How the stand reads a browser's request and writes its answer, whatever was asked."""

import gzip
import select
import socket
import ssl
import urllib.parse

from . import connections

_ZIP_ABOVE = 1024  # bytes; a smaller answer goes as it is
_QUIET_SECONDS = 60.0


def _hung_up(connection: socket.socket) -> bool:
    """Whether the peer has closed *connection*, which a page sends nothing on after its request."""
    if not select.select([connection], [], [], 0)[0]:
        return False

    if not isinstance(connection, ssl.SSLSocket):
        try:
            return not connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True

    timeout = connection.gettimeout()
    connection.settimeout(
        0
    )  # readable may be only part of a TLS record, which a blocking read waits out
    try:
        return not connection.recv(1)  # TLS sockets refuse MSG_PEEK
    except ssl.SSLWantReadError:
        return False
    except OSError:
        return True
    finally:
        connection.settimeout(timeout)


class Replies(connections.Traced):
    protocol_version = "HTTP/1.1"  # a page's calls share one connection, not one each
    timeout = _QUIET_SECONDS  # a connection that sends nothing for this long is closed
    _set_cookie = ""  # what this request's answer gives the browser to keep
    _reader_cookie = ""  # and who it comments on pages as

    def _common_headers(self) -> None:
        self.send_header("Referrer-Policy", "no-referrer")
        for cookie in filter(None, (self._set_cookie, self._reader_cookie)):
            self.send_header("Set-Cookie", cookie)

    def _send(
        self,
        status: int,
        content: bytes,
        kind: str,
        cache: str = "no-store",
        tag: str = "",
        hop: bool = False,
    ) -> None:
        zipped = len(content) > _ZIP_ABOVE and "gzip" in self.headers.get("Accept-Encoding", "")
        sent = gzip.compress(content, compresslevel=5) if zipped else content
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(sent)))
        self.send_header("Cache-Control", cache)
        self.send_header("Vary", "Accept-Encoding")
        if self.close_connection:
            self.send_header("Connection", "close")
        self._common_headers()
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        if tag:
            self.send_header("ETag", tag)
        if hop:
            self.send_header("Lemonaid-Hop", "1")  # the service worker keeps no copy (sw.js)
        self.end_headers()
        self.wfile.write(sent)

    def _redirect(self, to: str) -> None:
        self.send_response(302)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self._common_headers()
        self.end_headers()

    def _client(self) -> str:
        """The browser's address, also behind a proxy on this machine, such as `tailscale
        serve`, which connects from here and names the browser in X-Forwarded-For. `tailscale
        serve` replaces the header; a proxy that appends to it adds the last entry, and the
        browser may have sent the ones before it."""
        peer = self.client_address[0]
        here = peer.startswith("127.") or peer in ("::1", self.server.server_address[0])
        forwarded = self.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
        return forwarded if here and forwarded else peer

    def _gone(self) -> bool:
        """Whether the page closed its end of a stream: it sends nothing after asking, so
        anything to read means it hung up."""
        return _hung_up(self.connection)

    def _from_the_page(self) -> bool:
        """A call from the served page: JSON, from the page's own origin. A page on another site
        can POST here as a form does, and the call's effect would happen though it can't read
        the answer. A client that sends no Origin is not a browser page."""
        origin = self.headers.get("Origin")
        same = not origin or urllib.parse.urlsplit(origin).netloc == self.headers.get("Host")
        return same and self.headers.get_content_type() == "application/json"
