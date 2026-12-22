"""A question a lemon's harness asks its user, and what answering it in a terminal takes of one."""

import dataclasses
import typing as ty
from collections import abc

from ..front_end.interface import Press
from ..inbox import db


class Question(ty.NamedTuple):
    text: str
    header: str
    options: tuple[tuple[str, str], ...]  # (label, description)
    multi: bool


class Asked(ty.NamedTuple):
    id: str  # the harness's own for this asking, so an answer can't land on a later question
    questions: tuple[Question, ...]


class Answer(ty.NamedTuple):
    picked: tuple[int, ...]  # options, counted from 0
    other: str  # typed in place of, or in a multi-select question beside, the options


class Step(ty.NamedTuple):
    question: Question | None  # the screen must show it, unanswered, or None: a last confirmation
    presses: tuple[Press, ...]
    optional: bool = False  # not every harness release asks; skipped once the answer is recorded


@dataclasses.dataclass(frozen=True)
class Asker:
    name: str  # as the page names the harness
    pending: abc.Callable[[db.Notification], Asked | None]
    result: abc.Callable[[db.Notification, str], bool | None]
    """Whether the harness took the answer to an `Asked.id` (False: it recorded a refusal), or
    None while it has recorded neither."""
    plan: abc.Callable[[abc.Sequence[Question], abc.Sequence[Answer]], list[Step] | str]
    """The steps that give the answers, or why they can't be given."""
    ready: abc.Callable[[str, Question | None], str]
    """Why a screen doesn't show a step's question with nothing chosen yet, or ""."""
    still: abc.Callable[[str, Question | None], str]
    """Like `ready`, but allowing what a step's own keys change as they go in."""
