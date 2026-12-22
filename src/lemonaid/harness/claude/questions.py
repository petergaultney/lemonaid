"""A question Claude's AskUserQuestion tool waits on, and the keys that answer its dialog.

The questions come from the transcript, where the tool call is recorded before the dialog opens.
The hook's metadata can't serve: the generic permission_prompt that follows the question's
PermissionRequest replaces it.

The dialog's keys, as Claude Code 2.1 draws it: a digit picks that option of a single-select
question and moves on; the number after the last option starts typed text, which Enter ends.
In a multi-select question digits toggle options without moving the cursor, text is typed on the
row after the last option, and Enter on the row under that one moves on. With more than one
question, or in some releases one multi-select question, a last tab lists the answers over
"Submit answers", where the cursor already is.
"""

import json
import re
from collections import abc
from pathlib import Path

from ...front_end.interface import Press
from ...lemon_watchers.watcher import read_jsonl_tail
from ..questions import Answer, Asked, Question, Step

TOOL = "AskUserQuestion"
SUBMIT = "Submit answers"
_TAIL_BYTES = 256 * 1024


def _question(raw: object) -> Question | None:
    if not isinstance(raw, dict) or not str(raw.get("question") or "").strip():
        return None

    options = tuple(
        (str(each.get("label", "")), str(each.get("description", "")))
        for each in raw.get("options") or ()
        if isinstance(each, dict)
    )
    return Question(
        raw["question"], str(raw.get("header", "")), options, bool(raw.get("multiSelect"))
    )


def _blocks(record: dict) -> abc.Iterator[dict]:
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        yield from (each for each in content if isinstance(each, dict))


def _scan(transcript: Path) -> abc.Iterator[dict]:
    for line in read_jsonl_tail(transcript, _TAIL_BYTES):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            yield from _blocks(record)


def pending(transcript: Path) -> Asked | None:
    """The last AskUserQuestion call in *transcript* that has no result yet, or None."""
    asked: Asked | None = None
    for block in _scan(transcript):
        if block.get("type") == "tool_use" and block.get("name") == TOOL:
            found = [_question(q) for q in (block.get("input") or {}).get("questions") or ()]
            questions = tuple(q for q in found if q)
            asked = Asked(str(block.get("id", "")), questions) if questions else None
        elif asked and block.get("type") == "tool_result" and block.get("tool_use_id") == asked.id:
            asked = None
    return asked


def result(transcript: Path, asked_id: str) -> bool | None:
    """Whether Claude took the answer to call *asked_id* (False: it recorded a refusal), or None
    while *transcript* holds no result for it."""
    return next(
        (
            not block.get("is_error")
            for block in _scan(transcript)
            if block.get("type") == "tool_result" and block.get("tool_use_id") == asked_id
        ),
        None,
    )


def _checked(question: Question, answer: Answer) -> str:
    """Why *answer* can't answer *question*, or ""."""
    if any(not 0 <= at < len(question.options) for at in answer.picked):
        return f"{question.text!r} has no such option"

    if question.multi:
        return "" if answer.picked or answer.other.strip() else f"{question.text!r} has no answer"

    if len(answer.picked) + bool(answer.other.strip()) != 1:
        return f"{question.text!r} takes one answer"

    return ""


def _keys(question: Question, answer: Answer) -> abc.Iterator[Press]:
    typed = re.sub(r"\r?\n", " ", answer.other)  # a line break would end the text early
    yield from (Press(str(at + 1)) for at in dict.fromkeys(answer.picked))
    if not question.multi:
        if typed.strip():
            other = str(len(question.options) + 1)
            yield from (Press(other), Press(typed, text=True), Press("Enter"))

        return

    # digits leave the cursor on the first option; past the row under the text row, some
    # releases go on to "Chat about this"
    yield from (Press("Down") for _ in question.options)
    if typed.strip():
        yield Press(typed, text=True)
    yield from (Press("Down"), Press("Enter"))


def plan(questions: abc.Sequence[Question], answers: abc.Sequence[Answer]) -> list[Step] | str:
    """The steps that give *answers* to the dialog asking *questions*, or why they can't."""
    if len(answers) != len(questions):
        return f"{len(questions)} questions take {len(questions)} answers, not {len(answers)}"

    pairs = list(zip(questions, answers, strict=True))
    if why := next((w for q, a in pairs if (w := _checked(q, a))), ""):
        return why

    # a lone multi-select question gets the Submit tab from some releases only
    tab = len(questions) > 1 or questions[0].multi
    return [
        *(Step(q, tuple(_keys(q, a))) for q, a in pairs),
        *([Step(None, (Press("Enter"),), optional=len(questions) == 1)] if tab else []),
    ]
