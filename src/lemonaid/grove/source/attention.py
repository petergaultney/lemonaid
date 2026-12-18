"""Which unread lemons a group's unread count and age go by."""

import dataclasses
from collections import abc

from ..model import Lemon


def _counts(lemon: Lemon, nested: bool) -> bool:
    return not (nested or lemon.hidden) or bool(lemon.status)


def of_tree(members: abc.Sequence[Lemon]) -> tuple[Lemon, ...]:
    """*members*, a tree's main lemon first, with `counts_unread` set: a lemon nested under the
    main one, or hidden, draws attention only when its brief has a Status. Its own unread mark
    is unchanged."""
    return tuple(
        dataclasses.replace(lemon, counts_unread=_counts(lemon, nested=i > 0))
        for i, lemon in enumerate(members)
    )
