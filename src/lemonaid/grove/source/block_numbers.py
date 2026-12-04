"""Edits to which block has which digit: a home group drawn as block 0 with the lemons in no group,
and a group moved to the digit before or after its own, trading with a group already there.
"""

import time
from collections import abc
from pathlib import Path
from typing import Any

from ... import groups
from ...inbox import db
from ..layout import state
from ..model import Block
from . import digits


def with_home(saved: dict[str, Any], group: str) -> dict[str, Any]:
    """*saved* with *group* as the home group, or none for ""."""
    return {k: v for k, v in saved.items() if k != "home"} | ({"home": group} if group else {})


def set_home(group: str, where: Path | None = None) -> str:
    """Make *group* the home group, or clear it for ""; what happened, or why not."""
    if group:
        with db.connect() as conn:
            try:
                groups.store.find(conn, group)
            except LookupError as error:
                return str(error)

    state.update(lambda saved: with_home(saved, group), where)
    return (
        f'"{group}" is in the home block'
        if group
        else "the home block holds only lemons in no group"
    )


def renumber(
    found: abc.Sequence[Block],
    digit: str,
    offset: int,
    first: int = 0,
    where: Path | None = None,
    now: float | None = None,
) -> str:
    """Move block *digit*'s group *offset* digits along. Onto a group with live lemons it trades
    digits with that group (and places in the inbox's order); onto any other digit it takes it,
    and a group with no live lemons that held it loses it. *first* is the digit of the block of
    lemons in no group.
    """
    mine = next((b for b in found if b.name and b.digit == digit), None)
    if mine is None:
        return "only a group's block has a number to change"

    target = int(digit) + offset
    if target <= first or target > max(int(b.digit) for b in found if b.name):
        return f"block {digit} is already {'first' if offset < 0 else 'last'}"

    live = {b.name: b for b in found if b.name}
    now = time.time() if now is None else now

    def shift(saved: dict[str, Any]) -> dict[str, Any]:
        records = saved.get("digits", {}) | {
            name: {
                "digit": int(b.digit),
                "live": saved.get("digits", {}).get(name, {}).get("live", now),
            }
            for name, b in live.items()
        }
        return saved | {"digits": digits.shifted(records, live, mine.name, target)}

    state.update(shift, where)
    other = next((b for b in found if b.name and int(b.digit) == target), None)
    if other:
        with db.connect() as conn:
            groups.arrangement.swap(
                conn, groups.store.find(conn, mine.name), groups.store.find(conn, other.name)
            )
    return f'"{mine.name}" is block {target}'
