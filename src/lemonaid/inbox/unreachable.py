"""Why a lemon's conversation can't be reached, as the harness that knew it recorded on its row."""

from . import db

KEY = "unreachable"


def reason(row: db.Notification) -> str:
    """The sentence a harness left saying nothing can reach this lemon, or "" when none did."""
    return str(row.metadata.get(KEY) or "")
