"""What a Codex lemon's page shows."""

from pathlib import Path

from .. import conversation, slash
from ..inbox import db
from .harness_page import LIMIT, HarnessPage

_TIMEOUT = 20.0


def _commands(at: str) -> list[slash.entry.Command]:
    return slash.codex.read(Path(at), _TIMEOUT)


def _conversation(row: db.Notification) -> list[conversation.entry.Entry]:
    return conversation.codex.read(Path(str(row.metadata.get("session_path") or "")), LIMIT)


PAGE = HarnessPage("codex", _commands, conversation=_conversation)
