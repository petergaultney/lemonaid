"""What a thread in a brief is. Nothing of the brief is imported, since its view holds these."""

import dataclasses
from collections import abc


@dataclasses.dataclass(frozen=True)
class Turn:
    who: str
    at: str
    text: str  # Markdown
    lemon: bool  # the brief's own lemon says it, not its user


@dataclasses.dataclass(frozen=True)
class Settled:
    at: str
    reason: str = ""


@dataclasses.dataclass(frozen=True)
class Entry:
    number: int
    title: str  # what the first turn says, cut to one short line
    turns: tuple[Turn, ...]  # at least one
    collapsed: bool = False
    settled: Settled | None = None

    @property
    def waiting(self) -> bool:
        """Whether the lemon owes a reply: its user had the last word."""
        return not self.settled and not self.turns[-1].lemon

    @property
    def asks(self) -> bool:
        """Whether the lemon started it and waits for its user."""
        return not self.settled and self.turns[0].lemon and self.turns[-1].lemon


def label(number: int) -> str:
    return f"T{number}"


def asking_labels(entries: abc.Iterable[Entry]) -> list[str]:
    """The labels of the threads whose lemon waits for its user."""
    return [label(entry.number) for entry in entries if entry.asks]


def need(entry: Entry) -> str:
    """The Needs bullet that points to a thread the lemon started."""
    return f"{label(entry.number)}: {entry.title}"


def asking(asked: abc.Iterable[Entry], bullet: str) -> Entry | None:
    """The thread whose lemon waits for its user, that the Needs bullet *bullet* points to."""
    lead = bullet.split("\n", 1)[0].strip()
    return next((entry for entry in asked if entry.asks and need(entry) == lead), None)


def note(entry: Entry) -> str:
    """How *entry* stands, for a view to say under its turns, or ""."""
    if entry.settled:
        why = f": {entry.settled.reason}" if entry.settled.reason else ""
        return f"Settled {entry.settled.at}{why}"

    return "No answer yet" if entry.waiting else "Waiting for you" if entry.asks else ""
