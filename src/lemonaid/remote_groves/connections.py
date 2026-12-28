"""The groves this machine is connected to, each with the cookie its stand paired us with, in a
file only its owner can read. Without a connection, lemonaid shows nothing of another grove."""

import contextlib
import secrets
import urllib.parse
from collections import abc
from dataclasses import dataclass, field
from pathlib import Path

from ..stand.pairing import store

_FILE = "connected.json"


@dataclass(frozen=True)
class Connection:
    id: str  # given here, and kept when the grove is renamed or connected again
    url: str  # its stand's origin, as `https://host:port`
    name: str
    cookie: str = field(default="", repr=False)  # "" for a stand that pairs no one

    @property
    def folder(self) -> Path:
        return store.folder() / "remote" / self.id

    def lemon_page(self, channel: str) -> str:
        return f"{self.url}/lemon?channel={urllib.parse.quote(channel, safe='')}"


def origin(url: str) -> str:
    """*url*'s scheme, host and port, without which there is no stand to ask; ValueError for less."""
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError(f"{url!r} is not a stand's address, such as https://orchard:8770")

    return f"{parts.scheme}://{parts.netloc.lower()}"


def _all(found: dict) -> list[Connection]:
    return [
        Connection(id, entry["url"], entry["name"], entry.get("cookie", ""))
        for id, entry in found.get("groves", {}).items()
    ]


def listed() -> list[Connection]:
    """The first connected first."""
    return _all(store.read(_FILE))


def save(url: str, name: str, cookie: str) -> Connection:
    """Connect the stand at *url*, or replace the name and cookie of the connection it has."""
    with store.changing(_FILE) as found:
        id = next((c.id for c in _all(found) if c.url == url), "") or secrets.token_hex(6)
        found.setdefault("groves", {})[id] = {"url": url, "name": name, "cookie": cookie}
    return Connection(id, url, name, cookie)


@contextlib.contextmanager
def held(connection: Connection) -> abc.Iterator[bool]:
    """Whether *connection* is still connected, just as it is, which can't change until the block
    ends."""
    with store.held(_FILE) as found:
        yield connection in _all(found)


def named(wanted: str) -> list[Connection]:
    """The connections *wanted* names, by id, address or name."""
    address = wanted.strip().rstrip("/").lower()
    return [c for c in listed() if wanted in (c.id, c.name) or c.url == address]


def remove(connection: Connection) -> None:
    with store.changing(_FILE) as found:
        found.get("groves", {}).pop(connection.id, None)
