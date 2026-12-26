"""How a Claude lemon reads its mailbox."""

from ...inbox.channel import channel_id
from ..mail import Mail
from . import session_socket


def parked() -> dict[str, str]:
    """Why each Claude lemon parked in a background job runs no turns, by channel."""
    return {
        channel_id("claude", entry.session_id): session_socket.parked_reason(entry.parked_job)
        for entry in session_socket.live()
        if entry.parked_job and entry.session_id
    }


MAIL = Mail(
    held=parked,
    recovery=(
        'To bring it back and move its brief, see docs/recovery.md, under "A parked Claude lemon".'
    ),
)
