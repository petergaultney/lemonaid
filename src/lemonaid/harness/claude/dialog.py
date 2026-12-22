"""Reading Claude's AskUserQuestion dialog off its terminal screen."""

import re

from ...front_end import composer, screen_text
from ..questions import Question
from . import questions

# Claude Code's releases word these differently (2.1.330 capitalizes "Esc", for one)
_FOOTER = "esc to cancel"  # matched in any case
_OTHER = ("Type something else", "Type something.", "Type something")
_CHAT = re.compile(r"\s*(?:\u276f\s*)?\d+\.\s+Chat about this\s*")
_CANCEL = re.compile(r"\s*(?:\u276f\s*)?2\.\s+Cancel\s*")
_FIRST = re.compile(r"\s*\u276f\s*1\.")
_QUOTED = re.compile(r"^\s*\u2502")  # beside each line of a question
_CHECK = "\u2714"
_RULE = re.compile(r"\s*\u2500")
_CHOICE = re.compile(r"\s*(?:\u276f\s*)?(\d+)\.\s+(?:\[(.)\]\s+)?(.*?)\s*")


def _squeezed(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _end(lines: list[str]) -> int | None:
    """Where the dialog at the bottom of *lines* stops: at its footer, or, for a Submit tab drawn
    with none, after its last choice."""
    footer = max((i for i, line in enumerate(lines) if _FOOTER in line.lower()), default=None)
    if footer is not None:
        return footer

    last = max((i for i, line in enumerate(lines) if line.strip()), default=None)
    return None if last is None or not _CANCEL.fullmatch(lines[last]) else last + 1


def _dialog(screen: str) -> list[str] | None:
    """The lines of the question dialog *screen* shows, from the rule over it to its footer, or
    None when it shows none. A dialog replaces the composer, so a screen with one has none.

    A "Chat about this" choice under a second rule is left out: it isn't one of the question's."""
    if composer.draft(screen) is not None:
        return None

    lines = screen_text.visible(screen).splitlines()
    end = _end(lines)
    if end is None:
        return None

    rules = [i for i, line in enumerate(lines[:end]) if _RULE.match(line)]
    if rules and any(_CHAT.fullmatch(line) for line in lines[rules[-1] + 1 : end]):
        end = rules.pop()

    return lines[(rules[-1] + 1 if rules else 0) : end]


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
    above = lines[: choices[0][0]] if choices else lines
    asked = _squeezed(" ".join(_QUOTED.sub("", line) for line in above))
    if _squeezed(question.text) not in asked:
        return f"its terminal doesn't show {question.text!r}"

    drawn = {int(found[1]): (found[3], found[2]) for _, found in choices}
    labels = [_squeezed(label) for label, _ in question.options]
    if sorted(drawn) != list(range(1, len(labels) + 2)) or not all(
        _labelled(drawn[at + 1][0], want) for at, want in enumerate(labels)
    ):
        return f"its terminal shows other choices for {question.text!r}"

    # a multi-select answer counts its Downs from the first option
    moved = question.multi and not any(_FIRST.match(line) for line in lines)
    if fresh and (
        moved
        or drawn[len(labels) + 1][0] not in _OTHER
        or not all(_unpicked(mark, shown) for shown, mark in drawn.values())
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
