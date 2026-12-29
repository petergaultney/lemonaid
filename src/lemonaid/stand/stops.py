from ..front_end import location, pick, reach
from ..inbox import db


def stop(channel: str) -> str:
    """Interrupt the turn the lemon on *channel* is in. Returns why it couldn't, or ""."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return f"No live lemon on {channel}"

    if why := reach.outside(row):
        return why

    end = pick.named(location.of(row.metadata, row.switch_source).front_end)
    if end is None or end.interrupt is None:
        return "lemonaid can't stop a turn in this lemon's terminal"

    return end.interrupt(row)
