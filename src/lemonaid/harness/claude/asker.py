"""Claude's AskUserQuestion, as lemonaid reads and answers any harness's questions."""

from pathlib import Path

from ...inbox import db
from ..questions import Asker
from . import dialog, questions


def _transcript(row: db.Notification) -> Path:
    return Path(str(row.metadata.get("transcript_path") or ""))


ASKER = Asker(
    name="Claude",
    pending=lambda row: questions.pending(_transcript(row)),
    result=lambda row, asked_id: questions.result(_transcript(row), asked_id),
    plan=questions.plan,
    ready=dialog.ready,
    still=dialog.still,
)
