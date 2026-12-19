"""Ending lemons the user named from the grove, forced: whatever their Status, live children
or all, with `lemon end`'s own plan and coordinator. With their trees, their live descendants
end too, deepest first, and each tmux session left with no other live lemon is a place to toss.
"""

import json
import sqlite3
import subprocess
import typing as ty
from collections import abc

from ...brief import archive, status
from ...config import Config
from ...inbox import db
from ...lineage import links
from ...watch import lemon_restart
from . import coordinator, done, plan

NO_BRIEF = "no brief"  # what a lemon without one shows for its Status; `lemon end` can't end it


class Member(ty.NamedTuple):
    lemon_id: str
    channel: str  # "" for a lemon attached to no session
    name: str
    status: str  # its brief's Status, `done.NO_STATUS` for none, or NO_BRIEF
    session: str  # its tmux session, "" for none


def live_children(conn: sqlite3.Connection, lemon_id: str) -> list[str]:
    return links.live_children_of(conn, lemon_id, archive.attic_dir())


def _live_descendants(conn: sqlite3.Connection, lemon_id: str) -> list[str]:
    """Every live lemon below *lemon_id*, an ended one's live children included."""
    below = links.descendants(conn, lemon_id)
    live = {child for parent in [lemon_id, *below] for child in live_children(conn, parent)}
    return [i for i in below if i in live]


def _member(conn: sqlite3.Connection, target: str) -> Member:
    found = lemon_restart.named(conn, target)
    state = (
        status.split(found.brief.read_text()).status or done.NO_STATUS
        if found.brief is not None and found.brief.is_file()
        else NO_BRIEF
    )
    row = db.get_by_channel(conn, found.channel, unread_only=False) if found.channel else None
    return Member(
        found.lemon_id,
        found.channel,
        (row.name if row else "") or found.lemon_id,
        state,
        str(row.metadata.get("tmux_session") or "") if row and not row.is_archived else "",
    )


def members(conn: sqlite3.Connection, targets: abc.Iterable[str], with_trees: bool) -> list[Member]:
    """The lemons *targets* name (channels or Lemon-IDs), with their live descendants when
    *with_trees*, each once and deepest first, so a parent ends after its children."""
    named = [_member(conn, target) for target in dict.fromkeys(targets)]
    ids = list(
        dict.fromkeys(
            [
                *(m.lemon_id for m in named),
                *(
                    child
                    for m in (named if with_trees else [])
                    for child in _live_descendants(conn, m.lemon_id)
                ),
            ]
        )
    )
    every = {m.lemon_id: m for m in named}
    every |= {i: _member(conn, i) for i in ids if i not in every}
    depth = {i: len(links.ancestors(conn, i)) for i in ids}
    return [every[i] for i in sorted(ids, key=lambda i: -depth[i])]


_OTHERS = """
SELECT 1 FROM notifications
WHERE status != 'archived'
  AND json_extract(metadata, '$.tmux_session') = ?
  AND channel NOT IN (SELECT value FROM json_each(?))
LIMIT 1
"""


def sessions(conn: sqlite3.Connection, ending: abc.Sequence[Member]) -> list[str]:
    """The tmux sessions of *ending* that no other live lemon shares: the places to toss. Asked
    again once they have ended, a session with one that didn't end, or a newcomer, drops out."""
    channels = json.dumps([m.channel for m in ending if m.channel])
    return [
        session
        for session in dict.fromkeys(m.session for m in ending if m.session)
        if conn.execute(_OTHERS, (session, channels)).fetchone() is None
    ]


class Ended(ty.NamedTuple):
    member: Member
    ok: bool
    said: str


def end(conn: sqlite3.Connection, config: Config, member: Member, by: str) -> Ended:
    """End *member*, forced past its children, as long as its Status is still the one shown."""
    if member.status == NO_BRIEF:
        return Ended(member, False, f"{member.name}: not ended: it has no brief")

    try:
        planned = plan.build(
            conn, member.channel or member.lemon_id, config, [member.status], by, True
        )
        coordinator.run(planned)
    except (LookupError, ValueError, OSError, TimeoutError, subprocess.SubprocessError) as error:
        return Ended(member, False, f"{member.name}: not ended: {error}")

    return Ended(member, True, f"{member.name}: ended")
