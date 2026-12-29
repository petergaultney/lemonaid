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
    name: str  # what it was called here, or "" to go by its own name (`snapshots.name`)
    cookie: str = field(default="", repr=False)  # "" for a stand that pairs no one
    ca: str = field(default="", repr=False)  # the only authority to trust, in PEM; "" for the usual
    also: str = ""  # another origin of that stand, which other devices open its pages at first

    @property
    def addresses(self) -> tuple[str, ...]:
        """Where a browser opens that stand, best first, as its pages write an address."""
        origins = (each for each in (self.also, self.url) if each)
        return tuple(
            each.removesuffix(":443" if each.startswith("https:") else ":80") + "/"
            for each in origins
        )

    @property
    def folder(self) -> Path:
        return store.folder() / "remote" / self.id

    def lemon_page(self, channel: str) -> str:
        return f"{self.url}/lemon?channel={urllib.parse.quote(channel, safe='')}"


def origin(url: str) -> str:
    """*url*'s scheme, host and port, without which there is no stand to ask; ValueError for less."""
    parts = urllib.parse.urlsplit(url.strip())
    try:
        parts.port  # noqa: B018 - raises for one that isn't a port
        usable = parts.scheme in ("http", "https") and parts.hostname and not parts.username
        usable = usable and not any(c.isspace() for c in parts.netloc)
    except ValueError:
        usable = False
    if not usable:
        raise ValueError(f"{url!r} is not a stand's address, such as https://orchard:8770")

    return f"{parts.scheme}://{parts.netloc.lower()}"


def _called(entry: dict) -> str:
    """An entry with a `name` is from before `called`, when a grove nobody named was saved under its
    address's host."""
    if "called" in entry:
        return entry["called"]

    host = urllib.parse.urlsplit(entry["url"]).hostname
    return "" if entry.get("name") == host else entry.get("name", "")


def _all(found: dict) -> list[Connection]:
    return [
        Connection(
            id,
            entry["url"],
            _called(entry),
            entry.get("cookie", ""),
            entry.get("ca", ""),
            entry.get("also", ""),
        )
        for id, entry in found.get("groves", {}).items()
    ]


def listed() -> list[Connection]:
    """The first connected first."""
    return _all(store.read(_FILE))


def save(url: str, name: str, cookie: str, ca: str = "", also: str = "") -> Connection:
    """Connect the stand at *url*, or replace the rest of the connection it has."""
    with store.changing(_FILE) as found:
        id = next((c.id for c in _all(found) if c.url == url), "") or secrets.token_hex(6)
        entry = {"url": url, "called": name, "cookie": cookie} | ({"ca": ca} if ca else {})
        entry |= {"also": also} if also else {}
        found.setdefault("groves", {})[id] = entry
    return Connection(id, url, name, cookie, ca, also)


@contextlib.contextmanager
def held(connection: Connection) -> abc.Iterator[bool]:
    """Whether *connection* is still connected, just as it is, which can't change until the block
    ends."""
    with store.held(_FILE) as found:
        yield connection in _all(found)


def remove(connection: Connection) -> None:
    with store.changing(_FILE) as found:
        found.get("groves", {}).pop(connection.id, None)
