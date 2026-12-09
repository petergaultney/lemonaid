"""The lemon in each tmux pane, for the label client to show in a tab label.

A Claude or Codex hook records the pane its lemon runs in as `tmux_pane_identity`: the
pane ID and its tmux server's start time. It records the server's socket separately as
`tmux_socket`. tmux never reuses a pane ID within one server. The socket tells apart
servers started in the same second, and the start time tells apart servers that used the
same socket.
"""

import os
import sqlite3
import typing as ty
from collections import abc
from dataclasses import dataclass
from pathlib import Path

from ... import brief
from ...brief import names
from ...inbox import db, emoji, ended
from ...log import get_logger

_log = get_logger("tmux.pane_lemons")

TIMEOUT_SECONDS = 1.0  # every tab label waits on this read

PaneIdentity = tuple[str, str]  # a pane ID and its server's start time, both as tmux prints them


@dataclass(frozen=True)
class Lemon:
    """What a `lemon_label` template can show of a pane's lemon; "" for what it lacks."""

    name: str  # the name half of its brief ID, never ""
    slug: str  # the other half
    model: str  # as its inbox row records it
    emoji: str  # set for it in the inbox


def _pane(metadata: abc.Mapping[str, ty.Any], sockets: abc.Set[str]) -> PaneIdentity | None:
    recorded = metadata.get("tmux_socket")
    if not isinstance(recorded, str) or recorded not in sockets:
        return None
    match metadata.get("tmux_pane_identity"):
        case [str(pane_id), int(server_start)]:
            return pane_id, str(server_start)
        case _:
            return None


def _running(metadata: abc.Mapping[str, ty.Any]) -> bool:
    """Whether the row's session is not known to have stopped. A crashed lemon's row stays
    active for restore, and a plain session started in its pane has no row until its
    first prompt."""
    return metadata.get("exited_at") is None and not ended.cause(metadata)


def _lemon(row: db.Notification, brief_id: str, set_emoji: str) -> Lemon | None:
    """The row's lemon, or None when it has no brief or an older brief ID with no name."""
    name, slug = names.split_id(brief_id)
    model = row.metadata.get("model")
    return Lemon(name, slug, model if isinstance(model, str) else "", set_emoji) if name else None


def by_pane(
    rows: abc.Iterable[db.Notification],
    briefs: abc.Mapping[str, str],
    emojis: abc.Mapping[str, str],
    sockets: abc.Set[str],
) -> dict[PaneIdentity, Lemon]:
    """The lemon in each pane that *rows* record on one server, given each channel's brief
    ID and emoji. *sockets* holds every spelling of that server's socket the rows record.

    Rows recording the same pane (a session cleared, or one started after another) give
    it to the one heard from last, as `own_pane.idle` does. If that one has no brief, or
    an older brief ID with no name, the pane has no lemon, so its tab keeps its usual label.
    """
    lemons: dict[PaneIdentity, Lemon | None] = {}
    for row in sorted(rows, key=lambda r: max(r.created_at, r.turn_at or 0.0), reverse=True):
        pane = _pane(row.metadata, sockets) if _running(row.metadata) else None
        if pane is not None and pane not in lemons:
            lemons[pane] = _lemon(row, briefs.get(row.channel, ""), emojis.get(row.channel, ""))
    return {pane: lemon for pane, lemon in lemons.items() if lemon}


def spellings(socket: str, recorded: abc.Iterable[str]) -> set[str]:
    """The *recorded* sockets that name the same file as *socket*, as `home.elsewhere`
    compares them: a socket can be spelled through a symlink, as /tmp is on macOS."""
    if not socket:
        return set()  # realpath("") is the working directory
    server = os.path.realpath(socket)
    return {path for path in set(recorded) if os.path.realpath(path) == server}


def read(socket: str, db_path: Path | None = None) -> dict[PaneIdentity, Lemon]:
    """`by_pane` of the inbox's tmux lemons on *socket*, snoozed ones included; empty when the
    database can't be read, so every tab keeps its usual label."""
    try:
        with db.connect(db_path, timeout=TIMEOUT_SECONDS) as conn:
            rows = [
                *db.get_active(conn, switch_source="tmux"),
                *(row for row in db.get_snoozed(conn) if row.switch_source == "tmux"),
            ]
            recorded = (row.metadata.get("tmux_socket") for row in rows)
            sockets = spellings(socket, (path for path in recorded if isinstance(path, str)))
            return by_pane(rows, brief.identity.by_channel(conn), emoji.by_channel(conn), sockets)
    except sqlite3.Error as error:
        _log.warning("no lemons for tab labels: %s", error)
        return {}
