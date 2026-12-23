"""A tree's key as it is typed: its letter, `.` and its letter and a lemon's place, or `$` and its
letter, with a `,` before a letter that has one. Jumping and select mode both read it here, as the
grove window's `treeKey` (window/static/keys.js) does; tests/grove/key_cases.json holds them to it.
"""

import dataclasses
from collections import abc

from ..draw import lemon_list
from ..layout.labels import SPILL


@dataclasses.dataclass(frozen=True)
class Partial:
    """What's typed toward a tree's key."""

    sigil: str = ""  # "." toward another lemon, or "$" toward the whole tree
    comma: bool = False
    letter: str = ""  # the tree a dot and its letter opened, waiting for a lemon's place
    number: str = ""  # the `0` of a place past the tenth


@dataclasses.dataclass(frozen=True)
class Choice:
    letter: str
    place: int | None  # the lemon's place on the tree, or None for the whole tree


@dataclasses.dataclass(frozen=True)
class Refused:
    why: str


_SIGILS = {".": "a dot", "$": "$"}


def _place(partial: Partial, key: str, lemons: int) -> Partial | Choice | Refused:
    """The place typed after a dot and a tree's letter: 1 to 9, or 0 and a letter."""
    if key == "0" and lemons > 10 and not partial.number:
        return dataclasses.replace(partial, number="0")

    number = partial.number + key
    place = lemon_list.lemon_index(number)
    if place is None or place >= lemons:
        return Refused(f"no lemon {number} on this tree")
    return Choice(partial.letter, place)


def read(
    partial: Partial, key: str, lemons: abc.Mapping[str, int], sigils: str
) -> Partial | Choice | Refused | None:
    """What *key* makes of *partial*, among trees of *lemons* lemons by letter, where *sigils* are
    those that may start a key; None for a key that is no part of one. *key* may be a whole comma
    letter, as a click on a tree gives.
    """
    single = len(key) == 1
    if partial.comma:
        if not (single and key.islower()):
            return Refused("a comma takes a tree's letter")
        key = SPILL + key
    elif single and key in sigils:
        return Partial(sigil=key)
    elif partial.letter and (partial.number or (single and key.isdigit())):
        return _place(partial, key, lemons.get(partial.letter, 0))
    elif key == SPILL and not partial.letter:
        return dataclasses.replace(partial, comma=True)

    letter = key.removeprefix(SPILL)
    if not (len(letter) == 1 and letter.isalpha()):
        if partial.sigil:
            return Refused(f"{_SIGILS[partial.sigil]} takes a tree's letter")
        return None
    if letter.isupper():
        return Refused("another lemon is a dot, its tree's letter, a place")
    if key not in lemons:
        return Refused(f"no tree {key}")
    if partial.sigil == ".":
        if lemons[key] < 2:
            return Refused("that tree has one lemon: its letter alone chooses it")
        return Partial(letter=key)
    return Choice(key, None if partial.sigil == "$" else 0)
