"""Where `stand serve` listens, which can change while it runs: on the home network it listens
only while the laptop is there, and moves when the laptop's address does."""

import contextlib
import http.server
import socket
import ssl
import threading
import time
import typing as ty
from collections import abc

from ..log import get_logger
from . import connections
from .pairing import gate

_log = get_logger("stand")

HANDSHAKE_SECONDS = 10.0
CONNECTIONS = 64  # served at once; more are closed unanswered, so slow ones can't take every thread


class Place(ty.NamedTuple):
    address: str  # to listen on
    gate: gate.Gate  # what a request must pass there
    tls: ssl.SSLContext | None = None  # None speaks plain HTTP


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        handler: type[http.server.BaseHTTPRequestHandler],
        tls: ssl.SSLContext | None,
        let_in: gate.Gate,
    ) -> None:
        super().__init__(address, handler)
        self._tls = tls
        self._let_in = let_in
        self._open: dict[socket.socket, int] = {}  # each open connection's id (`connections`)
        self._open_lock = threading.Lock()
        self._stopped = False
        self._slots = threading.BoundedSemaphore(CONNECTIONS)

    def verify_request(self, request: socket.socket, client_address: tuple) -> bool:  # type: ignore[override]
        """Closes a connection from an address the gate doesn't answer before it gets a thread or a
        TLS handshake; the gate checks again for each request."""
        if gate.outside(self._let_in, client_address[0]):
            _log.info("closed a connection from %s, outside the network served", client_address[0])
            return False

        return True

    def process_request(self, request: socket.socket, client_address: tuple) -> None:  # type: ignore[override]
        if not self._slots.acquire(blocking=False):
            _log.info("%d connections open; closed one from %s", CONNECTIONS, client_address[0])
            self.shutdown_request(request)
            return

        super().process_request(request, client_address)

    def process_request_thread(self, request: socket.socket, client_address: tuple) -> None:  # type: ignore[override]
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def hang_up(self) -> None:
        """End every open connection, and any opened later, so none outlives the place it was
        accepted in: a kept-alive connection or a stream would otherwise go on past the gate that
        admitted it."""
        with self._open_lock:
            self._stopped = True
            for connection in self._open:
                with contextlib.suppress(OSError):
                    connection.shutdown(socket.SHUT_RDWR)

    def connection_id(self, connection: socket.socket) -> int:
        with self._open_lock:
            return self._open.get(connection, 0)

    def _wrapped(self, request: socket.socket) -> socket.socket | None:
        if self._tls is None:
            return request

        try:
            return self._tls.wrap_socket(request, server_side=True, do_handshake_on_connect=False)
        except OSError as error:
            _log.info("can't start TLS: %s", error)
            return None

    def _shaken(self, connection: socket.socket, client: str, number: int) -> bool:
        """The TLS handshake happens here, in the request's own thread, so a slow or broken one
        doesn't hold up the next connection."""
        if not isinstance(connection, ssl.SSLSocket):
            return True

        began = time.monotonic()
        connection.settimeout(HANDSHAKE_SECONDS)
        try:
            connection.do_handshake()
        except OSError as error:  # ssl.SSLError is one
            _log.info("a TLS handshake from %s failed: %s", client, error)
            connections.note(
                number,
                "tls-failed",
                client,
                ms=round((time.monotonic() - began) * 1000),
                error=str(error),
            )
            return False

        connection.settimeout(None)
        connections.note(number, "tls", client, ms=round((time.monotonic() - began) * 1000))
        return True

    def finish_request(self, request: socket.socket, client_address: tuple) -> None:  # type: ignore[override]
        number, accepted, client = connections.new_id(), time.monotonic(), client_address[0]
        connections.note(number, "admitted", client, port=client_address[1])
        connection = self._wrapped(request)
        if connection is None:
            return

        with self._open_lock:
            admitted = not self._stopped
            if admitted:
                self._open[connection] = number  # before the handshake, so hang_up ends that too
        try:
            if admitted and self._shaken(connection, client, number):
                super().finish_request(connection, client_address)
        finally:
            connections.note(
                number, "closed", client, ms=round((time.monotonic() - accepted) * 1000)
            )
            with self._open_lock:
                self._open.pop(connection, None)
            if connection is not request:
                connection.close()  # socketserver closes only the socket it accepted


def _start(
    place: Place,
    port: int,
    handler_for: abc.Callable[[gate.Gate], type[http.server.BaseHTTPRequestHandler]],
) -> _Server:
    server = _Server((place.address, port), handler_for(place.gate), place.tls, place.gate)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _stop(server: _Server) -> None:
    server.shutdown()
    server.server_close()
    server.hang_up()


def run(
    places: abc.Callable[[], Place | None],
    port: int,
    handler_for: abc.Callable[[gate.Gate], type[http.server.BaseHTTPRequestHandler]],
    told: abc.Callable[[Place | None], None],
    every: float,
    until: abc.Callable[[], bool] = lambda: False,
) -> None:
    """Listen where *places* says, asking again every *every* seconds; None means nowhere for now.
    *told* hears each change of place, a new certificate included."""
    running: tuple[Place, _Server] | None = None
    try:
        while not until():
            place = places()
            if running and running[0] != place:
                _stop(running[1])
                running = None
                if place is None:
                    told(None)
            if place is not None and running is None:
                running = (place, _start(place, port, handler_for))
                told(place)
            time.sleep(every)
    finally:
        if running:
            _stop(running[1])
