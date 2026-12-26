"""What a Claude Code lemon's page shows."""

from pathlib import Path

from .. import conversation, slash
from ..harness.claude import statusline
from ..inbox import db
from .harness_page import LIMIT, HarnessPage

_TIMEOUT = 20.0

# Commands whose answer Claude Code prints in its terminal and doesn't record in the conversation
# the page reads.
NOTES = {
    name: "shows only in the terminal"
    for name in ("context", "usage", "insights", "heapdump", "skill-doctor", "list-agents")
}


def _commands(at: str) -> list[slash.entry.Command]:
    return slash.claude.read(Path(at), NOTES, _TIMEOUT)


def _conversation(row: db.Notification) -> list[conversation.entry.Entry]:
    return conversation.claude.read(Path(str(row.metadata.get("transcript_path") or "")), LIMIT)


def _asked(row: db.Notification) -> object:
    return statusline.last_message_time(statusline.get_session_timestamp_file(row.metadata))


PAGE = HarnessPage("claude", _commands, conversation=_conversation, asked=_asked)
