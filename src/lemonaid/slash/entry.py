"""One command a harness takes, the same whichever harness reported it."""

import typing as ty

from ..harness.models import Model


class Command(ty.NamedTuple):
    text: str  # what is typed to run it, with its leading "/" or "$"
    hint: str  # its arguments, as the harness describes them, or ""
    about: str
    note: str = ""  # what it does differently from a browser, such as "opens in the terminal"
    choices: tuple[Model, ...] = ()  # the models `/model` takes
