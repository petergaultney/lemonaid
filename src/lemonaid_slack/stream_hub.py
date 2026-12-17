"""The socket owner's side of `streams`: serving each connected reader the events of the
channels it named, from the process that holds the gateway socket's lock."""

import contextlib
import json
import logging
import queue
import socket
import threading
from collections import abc

from . import streams

_QUEUE = 1000  # events the hub holds for one reader before dropping
_ACCEPT = 0.5  # seconds the hub waits for a connection before checking whether it is closing
_HELLO = 2**20  # bytes a reader's channel list may take

_log = logging.getLogger("lemonaid_slack.stream_hub")


class _Client:
    """One connected reader, sent to by its own thread so that a slow one holds up no other."""

    def __init__(self, conn: socket.socket, channels: abc.Collection[str]) -> None:
        self.conn = conn
        self.channels = frozenset(channels)
        self.queue: queue.Queue[tuple[int, dict] | None] = queue.Queue(_QUEUE)
        self.dropped = 0  # touched only by the thread that delivers
        self.gone = threading.Event()

    def wants(self, channel: str) -> bool:
        return not channel or streams.ALL in self.channels or channel in self.channels

    def put(self, record: dict) -> None:
        try:
            self.queue.put_nowait((self.dropped, record))
        except queue.Full:
            self.dropped += 1
            return

        self.dropped = 0

    def send(self) -> None:
        try:
            while (item := self.queue.get()) is not None:
                dropped, record = item
                lines = [*(streams.dropped_gap(dropped) for _ in range(bool(dropped))), record]
                self.conn.sendall("".join(json.dumps(r) + "\n" for r in lines).encode())
        except OSError as error:
            _log.info("a stream reader went away: %s", error)
        finally:
            self.gone.set()
            self.conn.close()

    def close(self) -> None:
        self.gone.set()
        with contextlib.suppress(OSError):  # already disconnected
            self.conn.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(queue.Full):  # its thread is sending, and fails on the closed conn
            self.queue.put_nowait(None)


class Hub:
    """Serves events to readers while this process holds the gateway socket's lock."""

    def __init__(self) -> None:
        path = streams.address()
        streams.private(path.parent)
        path.unlink(missing_ok=True)  # a dead owner's; the lock says no live process serves it
        self._path = path
        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server.bind(str(path))
        path.chmod(0o600)
        self._server.listen()
        self._server.settimeout(_ACCEPT)
        self._lock = threading.Lock()
        self._clients: list[_Client] = []
        self._closed = threading.Event()
        threading.Thread(target=self._accept, name="slack-streams", daemon=True).start()

    def _greet(self, conn: socket.socket) -> None:
        conn.settimeout(5)
        try:
            channels = json.loads(conn.makefile("rb").readline(_HELLO))
        except (OSError, ValueError) as error:
            _log.info("a stream reader did not say what it reads: %s", error)
            conn.close()
            return

        if not isinstance(channels, list) or not all(isinstance(c, str) for c in channels):
            _log.info("a stream reader sent channels that are not a list of strings")
            conn.close()
            return

        conn.settimeout(None)
        client = _Client(conn, channels)
        with self._lock:
            if self._closed.is_set():
                conn.close()
                return

            self._clients.append(client)
        threading.Thread(target=client.send, name="slack-stream-reader", daemon=True).start()
        with contextlib.suppress(OSError):
            conn.recv(1)  # a reader sends nothing more, so this returns when it hangs up
        client.close()

    def _accept(self) -> None:
        while not self._closed.is_set():
            try:
                conn, _ = self._server.accept()
            except TimeoutError:
                continue
            except OSError as error:
                if not self._closed.is_set():
                    _log.warning("stopped serving Slack streams: %s", error)
                return

            threading.Thread(target=self._greet, args=(conn,), daemon=True).start()

    def _live(self, channel: str) -> list[_Client]:
        with self._lock:
            self._clients = [c for c in self._clients if not c.gone.is_set()]
            return [c for c in self._clients if c.wants(channel)]

    def deliver(self, record: dict, name: abc.Callable[[str], str] | None = None) -> int:
        """Send *record* to each reader of its channel; how many there were. *name* gives the
        record its `channel_name`, asked only when someone reads the channel; it must answer at
        once. Called from one thread only."""
        clients = self._live(record["channel"])
        if clients and name is not None:
            record = record | {"channel_name": name(record["channel"])}
        for client in clients:
            client.put(record)
        return len(clients)

    def broadcast(self, record: dict) -> None:
        """Send *record*, such as a gap, to every reader, whatever its channels."""
        self.deliver({**record, "channel": ""})

    def close(self) -> None:
        with self._lock:
            self._closed.set()
            clients, self._clients = self._clients, []
        self._server.close()
        self._path.unlink(missing_ok=True)
        for client in clients:
            client.close()
