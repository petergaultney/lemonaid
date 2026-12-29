"""Whether text can be delivered to a lemon now, whichever front end it runs in."""

from .. import dev_sandbox
from ..inbox import db, unreachable
from . import interface, location


def outside(row: db.Notification) -> str:
    """`dev_sandbox.terminal_refusal` for the terminal *row* records."""
    return dev_sandbox.terminal_refusal(location.of(row.metadata, row.switch_source).instance)


def why_not(row: db.Notification, found: interface.FrontEnd | None) -> str:
    """Why nothing typed or mailed would reach *row*'s lemon, or "". A front end that can tell
    answers; the rest fall back on the reason its harness recorded on the row."""
    if why := outside(row):
        return why

    return found.reach(row) if found and found.reach else unreachable.reason(row)
