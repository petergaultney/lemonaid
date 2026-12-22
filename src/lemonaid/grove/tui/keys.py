"""What each key does in the grove: digits pick a block, letters a tree, `.` and a letter a
tree's other lemons, and `/` searches.

`step` is the whole of it: given where the grove is and a key, the next state and, when the
key chose a lemon, its channel. The screen only draws and switches.
"""

import dataclasses
from collections import abc

from ..draw import lemon_list
from ..layout.arrange import Arrangement
from ..layout.labels import SPILL
from ..model import Block, Lemon, Tree


@dataclasses.dataclass(frozen=True)
class Where:
    block: str = ""  # the zoomed-in block's digit
    digits: str = ""  # digits typed toward a block number
    dot: bool = False  # a `.` typed, waiting for the letter of a tree to pick lemons on
    comma: bool = False  # a `,` typed, waiting for the letter of a tree that has one
    tree: str = ""  # the letter of a tree whose lemons are being picked by number
    number: str = ""  # digits typed toward one of that tree's lemons
    search: str | None = None  # the search text while searching
    chosen: int = 0  # which search match `enter` takes
    note: str = ""  # a word for the prompt line about the last key
    editing: str = (
        ""  # an edit chosen in select mode (`rename`, `snooze`...), while it asks what it needs
    )
    picked_tree: str = ""  # the key of the tree chosen to rename, in the zoomed block
    picked_lemon: str = ""  # the channel of one lemon on it, or "" for the tree's session
    pan: tuple[float, float] = (0.0, 0.0)  # the grove point at the overview's top left, if panned
    selecting: bool = False  # select mode: keys choose without jumping, and letters edit the choice
    whole: bool = False  # in select mode, a `$` typed, waiting for the letter of a tree to choose
    selected_tree: str = ""  # in select mode, the letter of the chosen tree in the zoomed block
    selected_lemon: str = ""  # the channel of the chosen lemon on it, or "" for the whole tree


@dataclasses.dataclass(frozen=True)
class Match:
    block: Block
    tree: Tree
    lemon: Lemon


def matches(blocks: abc.Sequence[Block], text: str) -> list[Match]:
    """Lemons whose Brief-ID, tree or name has *text*; Brief-ID matches first."""
    needle = text.strip().lower()
    if not needle:
        return []

    found = [
        Match(block, tree, lemon)
        for block in blocks
        for tree in block.trees
        for lemon in tree.lemons
        if needle in f"{lemon.brief_id} {tree.key} {lemon.name}".lower()
    ]
    return sorted(found, key=lambda m: needle not in m.lemon.brief_id.lower())


def tree_at(block: Block, arrangement: Arrangement, letter: str) -> Tree | None:
    return next(
        (t for t in block.trees if arrangement.trees[(block.name, t.key)].letter == letter), None
    )


def names(blocks: abc.Iterable[Block], arrangement: Arrangement) -> dict[str, str]:
    """What to type to reach each lemon with a key, by channel: its block's digit, then its key
    on its tree, as `5s`, `5.s1` or `5.s0a`.
    """
    return {
        lemon.channel: block.digit + key
        for block in blocks
        for tree in block.trees
        for i, lemon in enumerate(tree.lemons)
        if (key := lemon_list.key(tree, arrangement.trees[(block.name, tree.key)].letter, i))
    }


def at_rest(where: Where) -> bool:
    """Whether nothing is zoomed into, typed, picked or noted, wherever the view is panned."""
    return dataclasses.replace(where, pan=(0.0, 0.0)) == Where()


def _has_spill(block: Block, arrangement: Arrangement) -> bool:
    return any(
        arrangement.trees[(block.name, tree.key)].letter.startswith(SPILL) for tree in block.trees
    )


def _block(blocks: abc.Sequence[Block], digit: str) -> Block | None:
    return next((b for b in blocks if b.digit == digit), None)


def _search_step(where: Where, key: str, blocks: abc.Sequence[Block]) -> tuple[Where, str]:
    found = matches(blocks, where.search or "")
    if key == "escape":
        return Where(), ""
    if key == "enter":
        return (Where(), found[where.chosen % len(found)].lemon.channel) if found else (where, "")
    if key == "backspace":
        return dataclasses.replace(where, search=(where.search or "")[:-1], chosen=0), ""
    if key in ("down", "up"):
        step = 1 if key == "down" else -1
        return dataclasses.replace(where, chosen=(where.chosen + step) % max(1, len(found))), ""
    if len(key) == 1:
        return dataclasses.replace(where, search=(where.search or "") + key, chosen=0), ""
    return where, ""


def _number_step(where: Where, key: str, tree: Tree) -> tuple[Where, str]:
    if key == "0" and len(tree.lemons) > 10 and not where.number:
        return dataclasses.replace(where, number="0"), ""

    typed = where.number + key
    index = lemon_list.lemon_index(typed)
    if index is None or index >= len(tree.lemons):
        return dataclasses.replace(where, number="", note=f"no lemon {typed} on this tree"), ""
    return Where(), tree.lemons[index].channel


def _dotted_step(where: Where, key: str, zoomed: Block, arrangement: Arrangement) -> Where:
    tree = tree_at(zoomed, arrangement, key)
    if tree is None:
        return dataclasses.replace(where, dot=False, note="a dot takes a tree's letter")
    if len(tree.lemons) < 2:
        return dataclasses.replace(where, dot=False, note="that tree has one lemon")
    return dataclasses.replace(where, dot=False, tree=key, number="")


def step(
    where: Where, key: str, blocks: abc.Sequence[Block], arrangement: Arrangement
) -> tuple[Where, str]:
    """The state after *key* (a Textual key name or character), and the channel it chose, or ""."""
    if where.search is not None:
        return _search_step(where, key, blocks)

    where = dataclasses.replace(where, note="")
    if key == "escape":
        if where.tree or where.dot or where.comma:
            return dataclasses.replace(where, dot=False, comma=False, tree="", number=""), ""
        return Where(pan=where.pan), ""
    if key == "slash" or key == "/":
        return Where(search=""), ""
    if key == "backspace":
        if where.tree or where.dot or where.comma or where.number:  # the whole typed key
            return dataclasses.replace(where, dot=False, comma=False, tree="", number=""), ""
        return Where(pan=where.pan), ""

    zoomed = _block(blocks, where.block)
    if key == ".":
        if not zoomed:
            return dataclasses.replace(where, note="type a block number first, or / to search"), ""
        return dataclasses.replace(where, dot=True, tree="", number="", digits=""), ""

    if key == "," and zoomed and not where.tree and not where.comma:
        return dataclasses.replace(where, comma=True, digits=""), ""

    if where.comma:
        where = dataclasses.replace(where, comma=False)
        if not (len(key) == 1 and key.islower()):
            return dataclasses.replace(where, dot=False, note="a comma takes a tree's letter"), ""

        key = SPILL + key

    if where.dot and zoomed:
        return _dotted_step(where, key, zoomed, arrangement), ""

    if key.isdigit() and len(key) == 1:
        if zoomed and where.tree:
            tree = tree_at(zoomed, arrangement, where.tree)
            return _number_step(where, key, tree) if tree else (Where(), "")
        typed = where.digits + key
        if not any(b.digit.startswith(typed) for b in blocks):
            typed = key
        if _block(blocks, typed):
            return Where(block=typed, digits=typed), ""
        if any(b.digit.startswith(typed) for b in blocks):  # numbers have gaps: `1` for `10`
            return dataclasses.replace(where, digits=typed), ""
        return dataclasses.replace(where, digits="", note=f"no block {typed}"), ""

    if where.number and zoomed and len(key) == 1:  # the letter after a lemon's `0`
        tree = tree_at(zoomed, arrangement, where.tree)
        return _number_step(where, key, tree) if tree else (Where(), "")

    if (len(key) == 1 and key.isalpha()) or key.startswith(SPILL):
        if not zoomed:
            return dataclasses.replace(where, note="type a block number first, or / to search"), ""
        if key.isupper():
            return dataclasses.replace(
                where, note="another lemon is a dot, its tree's letter, a place"
            ), ""

        tree = tree_at(zoomed, arrangement, key)
        if tree is None:
            return dataclasses.replace(
                where, note=f"no tree {key} in {zoomed.name or 'no group'}"
            ), ""
        return Where(), tree.lemons[0].channel

    return where, ""


def typing(where: Where) -> bool:
    """Whether the next key is part of something being typed: a search, an edit, a lemon's place."""
    return (
        where.search is not None
        or where.dot
        or where.comma
        or bool(where.tree)
        or bool(where.editing)
        or where.whole
    )


def half_typed(where: Where) -> bool:
    """Whether digits are typed that only begin a block's number."""
    return bool(where.digits) and where.digits != where.block


def uses(where: Where, key: str, blocks: abc.Sequence[Block], arrangement: Arrangement) -> bool:
    """Whether the grove has a meaning for *key* now; a key it doesn't use belongs to the inbox."""
    if where.search is not None or key in ("escape", "slash", "/", "backspace") or key.isdigit():
        return True

    if where.dot or where.comma:
        return len(key) == 1

    if where.tree and where.number:  # the letter after a lemon's `0`
        return len(key) == 1 and key.isalpha()

    zoomed = _block(blocks, where.block)
    return bool(
        zoomed
        and len(key) == 1
        and (
            key == "."
            or tree_at(zoomed, arrangement, key) is not None
            or (key == SPILL and _has_spill(zoomed, arrangement))
        )
    )


def reconcile(where: Where, before: abc.Sequence[Block], after: abc.Sequence[Block]) -> Where:
    """*where* for a refreshed grove: a zoomed block follows its group to a new number, and is let
    go when its group ended.
    """
    if not where.block:
        return where

    old = _block(before, where.block)
    new = next((b for b in after if old and b.name == old.name), None)
    if old is None or new is None:
        return Where(search=where.search, chosen=where.chosen, selecting=where.selecting)
    if new.digit == where.block:
        return where

    digits = where.digits if half_typed(where) else new.digit
    return dataclasses.replace(where, block=new.digit, digits=digits)
