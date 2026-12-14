"""Reading Claude's AskUserQuestion dialog off its terminal screen."""

import re

from ...front_end import composer, screen_text
from ..questions import Question
from . import questions

_FOOTER = "esc to cancel"
_OTHER = "Type something else"
_CHECK = "\u2714"
_RULE = re.compile(r"\s*\u2500")
_CHOICE = re.compile(r"\s*(?:\u276f\s*)?(\d+)\.\s+(?:\[(.)\]\s+)?(.*?)\s*")


def _squeezed(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _dialog(screen: str) -> list[str] | None:
    """The lines of the question dialog *screen* shows, from the rule over it to its footer, or
    None when it shows none. A dialog replaces the composer, so a screen with one has none."""
    if composer.draft(screen) is not None:
        return None

    lines = screen_text.visible(screen).splitlines()
    end = max((i for i, line in enumerate(lines) if _FOOTER in line), default=None)
    if end is None:
        return None

    top = max((i for i, line in enumerate(lines[:end]) if _RULE.match(line)), default=-1)
    return lines[top + 1 : end]


def _labelled(shown: str, want: str) -> bool:
    """A long label may wrap, so its first line is a start of it."""
    shown = _squeezed(shown)
    return bool(shown) and want.startswith(shown)


def _unpicked(mark: str | None, shown: str) -> bool:
    return mark in (None, " ") and _CHECK not in shown


def _shown(screen: str, question: Question | None, fresh: bool) -> str:
    lines = _dialog(screen)
    if lines is None:
        return "its terminal doesn't show the question dialog"

    if question is None:
        on = any(re.fullmatch(rf"\s*\u276f\s*1\.\s+{questions.SUBMIT}\s*", line) for line in lines)
        return "" if on else f"its terminal doesn't show {questions.SUBMIT!r} selected"

    choices = [(i, found) for i, line in enumerate(lines) if (found := _CHOICE.fullmatch(line))]
    asked = _squeezed(" ".join(lines[: choices[0][0]] if choices else lines))
    if _squeezed(question.text) not in asked:
        return f"its terminal doesn't show {question.text!r}"

    drawn = {int(found[1]): (found[3], found[2]) for _, found in choices}
    labels = [_squeezed(label) for label, _ in question.options]
    if sorted(drawn) != list(range(1, len(labels) + 2)) or not all(
        _labelled(drawn[at + 1][0], want) for at, want in enumerate(labels)
    ):
        return f"its terminal shows other choices for {question.text!r}"

    if fresh and not (
        _labelled(drawn[len(labels) + 1][0], _OTHER)
        and all(_unpicked(mark, shown) for shown, mark in drawn.values())
    ):
        return f"{question.text!r} is partly answered in its terminal; finish it there"

    return ""


def ready(screen: str, question: Question | None) -> str:
    """Why *screen* doesn't show *question*'s dialog with none of its choices made, or "". With
    no question, why it doesn't show the Submit tab with the cursor on submitting."""
    return _shown(screen, question, fresh=True)


def still(screen: str, question: Question | None) -> str:
    """Like `ready`, but allowing the choices and typed text an answer makes as it goes in."""
    return _shown(screen, question, fresh=False)
