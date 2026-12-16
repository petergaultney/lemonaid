"""Finding each starter lemon by its brief, and starting one that has never run."""

import argparse
import dataclasses
import datetime
import shlex
import shutil
import sqlite3
from pathlib import Path

from ....brief import archive, attached, child, created, identity, store
from ....brief import parent as brief_parent
from ....config import Config
from ....inbox import db
from ....launch import where
from ....launch.end import done
from ... import tmux
from . import pair, record

_BODY = """## Now

## Next

## PRs

## Docs

## Done

## Goal

$goal

## Watching
"""


class Failed(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Found:
    brief: Path
    lemon_id: str
    channel: str  # "" until a lemon takes the brief up
    session: str  # the tmux session it was last seen in, or was started in
    running: bool
    silent_window: str = ""  # the open window it was started in, while it hasn't reported in
    silent_socket: str = ""  # the tmux server that window is on
    ended: bool = False  # stopped on purpose, so a restore would leave it stopped


def _session_of(window: str, server: str) -> str:
    """The session *window* is in now on the tmux server it was made on; "" once it is gone."""
    if not window or not record.same_server(server):
        return ""

    listed = tmux.run(
        ["list-windows", "-a", "-F", "#{window_id}\t#{session_name}"], record.socket_of(server)
    ).stdout
    return dict(line.split("\t", 1) for line in listed.splitlines()).get(window, "")


def find(conn: sqlite3.Connection, starter: pair.Starter) -> Found | None:
    """The starter's newest brief and its lemon, wherever that was moved or renamed to."""
    briefs = sorted(store.briefs_dir().glob(f"????-??-??-{starter.slug}.md"))
    if not briefs:
        return None

    brief = briefs[-1].resolve()
    attached.claim_pending(conn)
    every = attached.for_paths(conn, [brief])
    newest = next((a for a in reversed(every) if a.channel), every[-1] if every else None)
    row = newest.notification if newest else None
    waiting = newest.pending_window_id if newest and not newest.channel else ""
    server = record.load().servers.get(starter.slug, "")
    silent_session = _session_of(waiting, server)
    return Found(
        brief,
        identity.from_path(brief),
        newest.channel if newest else "",
        silent_session or (newest.tmux_session if newest else ""),
        bool(row and done.running(row)),
        waiting if silent_session else "",
        record.socket_of(server) if silent_session else "",
        bool(row and row.is_archived),
    )


def write_brief(
    conn: sqlite3.Connection, starter: pair.Starter, today: datetime.date, parent_id: str
) -> Path:
    """The starter's brief; no `Parent:` line when *parent_id* is ""."""
    planned = store.new_lemon_id(store.briefs_dir() / f"{today.isoformat()}-{starter.slug}.md")
    text = child.render(
        _BODY,
        starter.title,
        planned,
        (parent_id, ""),
        today,
        {"goal": starter.goal},
        created=created.now(created.by(conn)),
    )
    path = store.create_named(
        starter.slug,
        today,
        lambda _: text if parent_id else brief_parent.with_parent(text, ""),
    )
    identity.ensure(conn, path, regenerate_on_collision=True)
    return path


def _free_session(wanted: str) -> str:
    """*wanted*, or it with a number when the user already has a session of that name."""
    taken = tmux.run(["list-sessions", "-F", "#{session_name}"]).stdout.splitlines()
    names = (wanted, *(f"{wanted}-{n}" for n in range(2, len(taken) + 3)))
    return next(name for name in names if name not in taken)


def start(config: Config, starter: pair.Starter, folder: Path, brief: Path, parent_id: str) -> str:
    """Start the starter's lemon in a tmux session of its own; returns the session's name."""
    session = _free_session(starter.session)
    size = shutil.get_terminal_size((160, 45))
    made = tmux.run(
        [
            *("new-session", "-d", "-s", session, "-c", str(folder)),
            *("-x", str(size.columns), "-y", str(size.lines)),
            *("-P", "-F", "#{window_id}\t#{window_index}"),
        ]
    )
    shell, _, index = made.stdout.strip().partition("\t")
    if made.returncode or not index:
        raise Failed(f"tmux could not make the session {session}: {made.stderr.strip()}")

    request = argparse.Namespace(
        harness="claude",
        preset="",
        shape="",
        docs="",
        lemon_arg=[],
        lemon_args=[],
        prompt="",
        brief=str(brief),
        parent=parent_id,
        group=[],
        name=starter.title,
        no_check=True,
        untracked=False,
    )
    record.started(starter.slug, identity.from_path(brief), record.server())
    _, error = where.in_window(request, config, session, str(int(index) + 1))
    if error:
        tmux.run(["kill-session", "-t", f"={session}"])
        raise Failed(error)

    tmux.run(["kill-window", "-t", shell])
    return session


def silent_advice(starter: pair.Starter, found: Found) -> str:
    """What to do about a lemon that was started and hasn't reported in. The commands name the
    tmux server, because another one can have a window with the same ID."""
    tmux_there = f"tmux -S {shlex.quote(found.silent_socket)}"
    return (
        f"{starter.title}: started in tmux window {found.silent_window} (session {found.session}),"
        " but hasn't reported in yet. It may be waiting at a question."
        f"\n  Look at it:  {tmux_there} attach -t '{found.silent_window}'"
        f"\n  Give up on it:  {tmux_there} kill-window -t '{found.silent_window}'"
    )


def channel_of(conn: sqlite3.Connection, brief: Path) -> str:
    """The channel of the lemon that took *brief* up, or "" while none has."""
    attached.claim_pending(conn)
    return next((a.channel for a in attached.for_paths(conn, [brief]) if a.channel), "")


def startable(found: Found) -> bool:
    """Whether a new lemon can take the brief: none ever did, or the one that did was ended."""
    return not found.running and (not found.channel or found.ended)


def latest(starter: pair.Starter) -> Found | None:
    with db.connect() as conn:
        return find(conn, starter)


def reopen(starter: pair.Starter) -> Found | None:
    """`latest`, after bringing back a brief that ending the lemon archived, so that a new lemon
    keeps its Brief-ID and its children."""
    if found := latest(starter):
        return found

    with db.connect() as conn:
        try:
            archive.revive(conn, record.load().lemons.get(starter.slug, ""), why="bootstrap")
        except LookupError:
            return None

        return find(conn, starter)
