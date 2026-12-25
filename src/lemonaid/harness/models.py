"""The models a lemon's harness offers, and which harnesses lemonaid can switch between them."""

import dataclasses
import re
import typing as ty
from collections import abc

from ..config import Config
from ..front_end.interface import FrontEnd
from ..inbox import db

_MARKS = re.compile(r"\((?:current|default|recommended)\)|\u2714")


class Model(ty.NamedTuple):
    name: str  # as the harness takes it
    label: str  # as its picker shows it
    about: str
    resolved: str = ""  # the model an alias such as `opus` stands for now
    effort: str = ""  # its default reasoning effort, where a switch sets one


@dataclasses.dataclass(frozen=True)
class Switcher:
    name: str  # as the page names the harness
    switch: abc.Callable[[db.Notification, Model, FrontEnd | None, Config], str]
    """Run the lemon's next turn, and those after it, on a model its harness offers, leaving the
    user's default for new sessions alone. Returns why it couldn't, or ""."""


def plain(label: str) -> str:
    """*label* without a picker's marks, case and punctuation, which one harness's own places
    don't agree on (`GPT-6-Sol` and `GPT-6 Sol (current)`)."""
    return re.sub(r"[^a-z0-9]", "", _MARKS.sub("", label).lower())


def named(name: str, offered: abc.Iterable[Model]) -> Model | None:
    """The model *name* names exactly, by its name, what it stands for, or its label. `default`
    stands for a model that has a line of its own, which comes first."""
    models = sorted(offered, key=lambda each: each.name == "default")
    lower = name.strip().lower()
    return next(
        (each for each in models if each.name.lower() == lower),
        next(
            (
                each
                for each in models
                if lower and (each.resolved.lower() == lower or plain(each.label) == plain(name))
            ),
            None,
        ),
    )
