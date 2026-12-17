"""Channel names for stream records, looked up off the socket's thread: the gateway asks for a
name with every event, and must not wait on Slack to get one."""

import json
import logging
import queue
import threading
import time
from collections import abc
from pathlib import Path

from . import api, host, session, wakes

_RETRY = 300.0  # seconds before a channel whose lookup failed is asked about again
_IDLE = 60.0  # seconds the lookup thread waits for work before it exits
_PENDING = 100

_log = logging.getLogger("lemonaid_slack.channel_names")


def _path() -> Path:
    return wakes.state_dir() / "channels.json"


def fetch(current: session.Session, channel: str) -> str | None:
    """The channel's name ("" for a direct message), or None when Slack would not say."""
    try:
        return api.call(current, "conversations.info", channel=channel)["channel"].get("name") or ""
    except (api.Failed, api.Unavailable, api.Expired, KeyError) as error:
        _log.info("no name for %s: %s", channel, error)
        return None


class Names:
    """Answers at once with the name it knows, or "" while a background thread asks *lookup*."""

    def __init__(self, lookup: abc.Callable[[str], str | None]) -> None:
        self._lookup = lookup
        self._lock = threading.Lock()
        try:
            self._known: dict[str, str] = json.loads(_path().read_text())
        except (OSError, ValueError):
            self._known = {}
        self._failed_at: dict[str, float] = {}
        self._asked: set[str] = set()
        self._todo: queue.Queue[str] = queue.Queue(maxsize=_PENDING)
        self._worker: threading.Thread | None = None

    def _work(self) -> None:
        while True:
            try:
                channel = self._todo.get(timeout=_IDLE)
            except queue.Empty:
                with self._lock:
                    if self._todo.empty():
                        self._worker = None
                        return
                continue
            name = self._lookup(channel)
            with self._lock:
                self._asked.discard(channel)
                if name is None:
                    self._failed_at[channel] = time.monotonic()
                    continue
                self._known[channel] = name
                known = dict(self._known)
            host.write_json(_path(), known)

    def __call__(self, channel: str) -> str:
        with self._lock:
            if channel in self._known:
                return self._known[channel]

            failed = time.monotonic() - self._failed_at.get(channel, -_RETRY) < _RETRY
            if failed or channel in self._asked:
                return ""
            try:
                self._todo.put_nowait(channel)
            except queue.Full:
                return ""
            self._asked.add(channel)
            if self._worker is None:
                self._worker = threading.Thread(
                    target=self._work, name="slack-channel-names", daemon=True
                )
                self._worker.start()
            return ""
