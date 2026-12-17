"""Slack events from the process holding the gateway socket to each process reading them, over a
Unix socket that only the user can connect to. Nothing an event says is written to disk, and a
reader that dies leaves nothing behind.

The socket's owner serves the events (`stream_hub.Hub`). A `Reader` connects, sends the channels it wants
as one JSON line (`ALL` for every channel), and then receives each matching event as a JSON
line. A reader that falls behind, or reconnects because another process took over the socket,
gets a gap record where events may be missing.
"""

import contextlib
import errno
import hashlib
import json
import logging
import os
import socket
import stat
import threading
import time
import typing as ty
from collections import abc
from pathlib import Path

from . import events, wakes

ALL: ty.Final = "*"  # in a reader's channels: every channel the socket sees
_HELD = 10000  # events a reader holds between drains before dropping
_RETRY = 0.2  # seconds between a reader's attempts to connect
_OUTAGE = 30.0  # seconds without a connection before a reader says events may be missing

_log = logging.getLogger("lemonaid_slack.streams")


def private(directory: Path) -> Path:
    directory.mkdir(mode=0o700, exist_ok=True)
    found = directory.lstat()
    if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid():
        raise OSError(errno.EPERM, "not a directory of this user's", str(directory))

    directory.chmod(0o700)
    return directory


def address() -> Path:
    """The socket's path: short, since macOS allows 104 bytes, and one per state directory."""
    key = hashlib.sha256(str(wakes.state_dir().resolve()).encode()).hexdigest()[:16]
    return Path(f"/tmp/lemonaid-{os.getuid()}") / f"slack-{key}.sock"


def ours(path: Path, uid: int) -> bool:
    """Whether *path* is a socket of *uid*'s in a folder only *uid* can enter, so a reader tells
    its channels to no one else and takes records from no one else."""
    try:
        folder, found = path.parent.lstat(), path.lstat()
    except OSError:
        return False

    return (
        stat.S_ISDIR(folder.st_mode)
        and folder.st_uid == uid
        and not folder.st_mode & 0o077
        and stat.S_ISSOCK(found.st_mode)
        and found.st_uid == uid
    )


def _gap(reason: str, dropped: int = 0) -> dict:
    return events.gap(reason, **({"dropped": dropped} if dropped else {})) | {"channel": ""}


def dropped_gap(dropped: int) -> dict:
    return _gap(f"{dropped} events dropped: the reader fell behind", dropped)


class Reader:
    """Receives *channels*' events from whichever process serves them, connecting again when
    that process changes; `drain` takes what has arrived."""

    def __init__(self, channels: abc.Collection[str]) -> None:
        self._hello = (json.dumps(sorted(channels)) + "\n").encode()
        self._address = address()
        self._lock = threading.Lock()
        self._held: list[dict] = []
        self._dropped = 0
        self._conn: socket.socket | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="slack-stream", daemon=True)
        self._thread.start()

    def _hold(self, record: dict) -> None:
        with self._lock:
            if len(self._held) >= _HELD:
                self._dropped += 1
                return

            if self._dropped:
                self._held.append(dropped_gap(self._dropped))
                self._dropped = 0
            self._held.append(record)

    def _connect(self) -> socket.socket | None:
        if not ours(self._address, os.getuid()):
            return None

        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            conn.connect(str(self._address))
            conn.sendall(self._hello)
        except OSError:
            conn.close()
            return None

        with self._lock:
            if self._stop.is_set():
                conn.close()
                return None

            self._conn = conn
        return conn

    def _receive(self, conn: socket.socket) -> None:
        try:
            for line in conn.makefile("rb"):
                try:
                    self._hold(json.loads(line))
                except ValueError:
                    _log.warning("skipped a stream line that is not JSON")
        except OSError as error:
            _log.info("the stream connection ended: %s", error)
        finally:
            with self._lock:
                self._conn = None
            conn.close()

    def _run(self) -> None:
        connected, told = False, False
        lost_at = time.monotonic()
        while not self._stop.is_set():
            conn = self._connect()
            if conn is None:
                if not told and time.monotonic() - lost_at >= _OUTAGE:
                    _log.warning("no lemonaid process serves Slack streams at %s", self._address)
                    self._hold(_gap("no lemonaid process is serving Slack's events"))
                    told = True
                self._stop.wait(_RETRY)
                continue

            if connected and not told:
                self._hold(_gap("another lemonaid process took over Slack's socket"))
            connected, told = True, False
            self._receive(conn)
            lost_at = time.monotonic()

    def drain(self) -> list[dict]:
        """What has arrived since the last drain, oldest first; a gap last when events were
        dropped after those."""
        with self._lock:
            held, dropped = self._held, self._dropped
            self._held, self._dropped = [], 0
        return [*held, *(dropped_gap(dropped) for _ in range(bool(dropped)))]

    def close(self) -> None:
        with self._lock:
            self._stop.set()
            conn = self._conn
        if conn is not None:
            with contextlib.suppress(OSError):  # already disconnected
                conn.shutdown(socket.SHUT_RDWR)
        self._thread.join(timeout=2)
