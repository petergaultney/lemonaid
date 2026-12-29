"""This grove's own name and color, which whoever runs it gives it from this machine. Every view of
the grove shows them by default: the stand's pages, the grove window, the inbox and the terminal
grove. They live in the grove's database, so two groves on one machine, each with its own
database, keep their own.
"""

import colorsys
import dataclasses
import socket
import sqlite3
from typing import Any

from . import palette
from .inbox import db


@dataclasses.dataclass(frozen=True)
class GroveName:
    name: str = ""  # "" when none is given: each view then names the grove as it always has
    color: str = ""  # `#rrggbb`, or "" when none is given


UNNAMED = GroveName()
_NAME_CHARS = 60  # as a browser's own list keeps a grove's name (`stand/groves.js`)


def host() -> str:
    """This machine's short name, for a grove given a color but no name."""
    return socket.gethostname().split(".")[0] or "this machine"


def cleaned(name: str) -> str:
    return "".join(c for c in name if c.isprintable()).strip()[:_NAME_CHARS]


def said(grove: GroveName) -> dict[str, Any]:
    """What a grove's data says of it, for another grove or a page to name it by."""
    return {"named": dataclasses.asdict(grove), "host": host()}


def hued(url: str) -> str:
    """A color for a grove nobody gave one, from its address, as the stand's pages choose it."""
    hue = 0
    for c in url:
        hue = (hue * 31 + ord(c)) % 360
    return "#" + "".join(f"{round(255 * v):02x}" for v in colorsys.hls_to_rgb(hue / 360, 0.6, 0.8))


def ink(color: str) -> str:
    """Text that reads on *color*: dark on a light color, light on a dark one, as the stand's
    pages choose it (`stand/groves.js`)."""
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return "#0b0e13" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.5 else "#f4f6fa"


def read(conn: sqlite3.Connection) -> GroveName:
    row = conn.execute("SELECT name, color FROM grove_name").fetchone()
    return GroveName(row["name"], row["color"]) if row else UNNAMED


def save(conn: sqlite3.Connection, name: str, color: str) -> GroveName:
    """Gives the grove *name* and *color* ("" for none), as cleaned to be saved. ValueError for a
    color that isn't `#rrggbb`."""
    color = color.strip().lower()
    if color and not palette.is_color(color):
        raise ValueError(f"{color!r} is not a color like #2e7d5b")

    grove = GroveName(cleaned(name), color)
    conn.execute("DELETE FROM grove_name")
    conn.execute("INSERT INTO grove_name (name, color) VALUES (?, ?)", (grove.name, grove.color))
    conn.commit()
    return grove


def current() -> GroveName:
    with db.connect() as conn:
        return read(conn)
