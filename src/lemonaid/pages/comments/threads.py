"""Threads built from a page's comment records (`log`)."""

import typing as ty
from collections import abc

from . import log


class Thread(ty.NamedTuple):
    id: str  # its first comment's
    file: str  # which of the page's files it is on
    anchor: dict[str, ty.Any] | None  # the text it is about; None for the whole page
    comments: tuple[log.Record, ...]
    resolved: bool

    @property
    def quote(self) -> str:
        return str((self.anchor or {}).get("quote", ""))

    @property
    def waiting(self) -> bool:
        """Whether its lemon has the next move."""
        return not self.resolved and self.comments[-1].get("by") != "lemon"


def of(records: abc.Sequence[log.Record]) -> list[Thread]:
    """Every thread, oldest first."""
    within: dict[str, list[log.Record]] = {}
    roots = log.roots(records)
    for record in records:
        if root := roots.get(record.get("id", "")):
            within.setdefault(root, []).append(record)
    resolved = {r["resolves"] for r in records if "resolves" in r}
    return [
        Thread(
            root,
            str(comments[0].get("file", "")),
            comments[0].get("anchor"),
            tuple(comments),
            root in resolved,
        )
        for root, comments in within.items()
    ]
