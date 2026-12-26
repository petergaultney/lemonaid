"""Whether a lemon's conversation is still on disk for its harness to resume."""

from collections import abc

from . import db, session_kinds


def missing(rows: abc.Iterable[db.Notification]) -> set[str]:
    """The channels of *rows* whose conversation is gone, so a resume would start an empty one
    under the lemon's name."""
    rows = list(rows)
    return {
        channel
        for each in session_kinds.every()
        for channel in each.gone(
            [row for row in rows if row.channel.partition(":")[0] == each.name]
        )
    }


def transcript_missing(row: db.Notification) -> bool:
    return row.channel in missing([row])
