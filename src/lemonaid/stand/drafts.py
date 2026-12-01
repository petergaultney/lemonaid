"""Text left typed, unsent, in a lemon's composer, which keeps the stand from typing into it."""

from ..front_end import interface, location, pick
from ..inbox import db


def _found(channel: str) -> tuple[db.Notification | None, interface.FrontEnd | None]:
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return None, None

    return row, pick.named(location.of(row.metadata, row.switch_source).front_end)


def of(channel: str) -> str:
    """What the lemon on *channel* has typed in its composer; "" also where that can't be read."""
    row, end = _found(channel)
    if row is None or end is None or end.draft is None:
        return ""

    return end.draft(row) or ""


def clear(channel: str) -> str:
    """Empty the lemon's composer. Returns why it couldn't, or ""."""
    row, end = _found(channel)
    if row is None:
        return f"No live lemon on {channel}"

    if end is None or end.clear_draft is None:
        return "lemonaid can't clear a draft in this lemon's terminal"

    return end.clear_draft(row)
