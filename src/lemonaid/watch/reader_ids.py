"""The Brief-IDs a doc reader's comment blocks carry as their id, so a plugin counts a block as
the reader's by its id even after the reader's name changed: the attached brief whose name
the reader signs with, and every ID that brief was rerolled from."""

import sqlite3
from collections import abc

from ..brief import identity
from ..inbox import db
from . import signature


def _names(signatures: abc.Iterable[str]) -> set[str]:
    return {parsed[0] if (parsed := signature.parse(s)) else s.replace(" ", "") for s in signatures}


def ids(conn: sqlite3.Connection, signatures: abc.Iterable[str]) -> frozenset[str]:
    """Only attached briefs are matched: a name an archived lemon held may be taken again."""
    names = _names(signatures)
    current = {i for i in identity.by_channel(conn).values() if identity.brief_name(i) in names}
    return frozenset(current) | frozenset(
        row[0]
        for lemon_id in current
        for row in conn.execute("SELECT old_id FROM lemon_aliases WHERE lemon_id = ?", (lemon_id,))
    )


def of(signatures: abc.Iterable[str]) -> frozenset[str]:
    with db.connect() as conn:
        return ids(conn, signatures)
