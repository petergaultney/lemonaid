"""Select mode: keys choose a block, a tree or a lemon without jumping to it, and single letters
edit the choice.

The choosing follows the jump grammar, `5` a block, `5s` a tree's first lemon and `5.s1` another
lemon on it, and `5$s` chooses the whole tree; a `,` goes before the letter of a tree that has one.
Zoomed into a block with nothing chosen, a letter chooses a tree; a block is recolored through any of
its trees' `c`. A key that chooses or does nothing leaves select mode, so that the next one can't
choose a tree.
"""

import dataclasses
from collections import abc

from ..layout.arrange import Arrangement
from ..model import Block, Lemon, Tree
from . import choice, keys, picking, tree_key

VERBS = {
    "r": "rename",
    "s": "snooze",
    "a": "archive",
    "p": "pin",
    "g": "group",
    "t": "graft",
    "c": "color",
}
FAR_VERBS = {"x": "remove", "l": "look"}  # for lemons shown from other groves
DEFAULT_KEY = "tab"

Step = tuple[keys.Where, str, picking.Target | None]


def _block(blocks: abc.Sequence[Block], digit: str) -> Block | None:
    return next((b for b in blocks if b.digit == digit), None)


def _cleared(where: keys.Where) -> keys.Where:
    return dataclasses.replace(
        where,
        selected_tree="",
        selected_lemon="",
        dot=False,
        comma=False,
        whole=False,
        tree="",
        number="",
    )


def _noted(where: keys.Where, note: str) -> Step:
    return dataclasses.replace(where, note=note), "", None


def _cancelled(where: keys.Where, why: str) -> Step:
    """Out of select mode, in the same block."""
    left = keys.Where(block=where.block, digits=where.block, pan=where.pan)
    return _noted(left, f"{why}: selection cancelled")


def _back(where: keys.Where) -> keys.Where:
    """Half-typed keys undone, else the choice, back to its block, else the block."""
    if where.number:
        return dataclasses.replace(where, number="")
    if where.dot or where.comma or where.whole or where.tree or where.selected_tree:
        return _cleared(where)
    return keys.Where(selecting=True, pan=where.pan)


def _neighbor(where: keys.Where, tree: Tree, lemon: Lemon, by: int) -> keys.Where:
    """The lemon *by* places along *tree*'s list from *lemon*, stopping at either end."""
    at = min(max(0, tree.lemons.index(lemon) + by), len(tree.lemons) - 1)
    return dataclasses.replace(where, selected_lemon=tree.lemons[at].channel)


def _edit(
    where: keys.Where,
    verb: str,
    blocks: abc.Sequence[Block],
    arrangement: Arrangement,
    found: tuple[Block, Tree, Lemon | None],
) -> Step:
    block, tree, lemon = found
    action = (VERBS | FAR_VERBS)[verb]
    if action == "color":
        if not block.name:
            return _noted(where, "lemons in no group have no color")
        editing = dataclasses.replace(where, editing=action)
        return editing, "", picking.target(editing, blocks, arrangement, block, None)

    if problem := picking.refusal(action, tree):
        return _noted(where, problem)

    whole = "" in picking.edit_choices(action, tree)  # not a one-lemon tree, or a dir's rename
    channel = lemon.channel if lemon else "" if whole else tree.lemons[0].channel
    editing = dataclasses.replace(where, editing=action, picked_tree=tree.key, picked_lemon=channel)
    return editing, "", picking.target(editing, blocks, arrangement, block, tree)


def _searched(
    where: keys.Where, key: str, blocks: abc.Sequence[Block], arrangement: Arrangement
) -> Step:
    """A search that chooses its match rather than jumping to it."""
    if key == "escape":
        return keys.Where(selecting=True, pan=where.pan), "", None
    found = keys.matches(blocks, where.search or "")
    if key == "enter" and found:
        match = found[where.chosen % len(found)]
        letter = arrangement.trees[(match.block.name, match.tree.key)].letter
        return (
            keys.Where(
                block=match.block.digit,
                pan=where.pan,
                selecting=True,
                selected_tree=letter,
                selected_lemon=match.lemon.channel,
            ),
            "",
            None,
        )
    where, _ = keys.step(where, key, blocks, arrangement)
    return where, "", None


def _tree_keys(
    where: keys.Where, key: str, blocks: abc.Sequence[Block], arrangement: Arrangement
) -> Step:
    """A key toward a tree or a lemon of the zoomed block, with nothing chosen yet, or one that
    starts choosing another.
    """
    zoomed = _block(blocks, where.block)
    lemons = keys.lemon_counts(zoomed, arrangement) if zoomed else {}
    read = tree_key.read(keys.partial(where), key, lemons, ".$")
    if read is None:
        return _cancelled(where, "that key does nothing in select mode")
    if zoomed is None:
        return _cancelled(where, "type a block number first, or / to search")

    cleared = dataclasses.replace(_cleared(where), digits="")
    match read:
        case tree_key.Refused(why):
            return _cancelled(where, why)
        case tree_key.Partial() as typed:
            return keys.typed_so_far(cleared, typed), "", None
        case tree_key.Choice(letter, place):
            tree = keys.tree_at(zoomed, arrangement, letter)
            assert tree is not None
            channel = "" if place is None else tree.lemons[place].channel
            chosen = dataclasses.replace(cleared, selected_tree=letter, selected_lemon=channel)
            return chosen, "", None


def _verb(
    where: keys.Where,
    key: str,
    blocks: abc.Sequence[Block],
    arrangement: Arrangement,
    found: tuple[Block, Tree, Lemon | None],
) -> Step:
    """A letter typed with a tree or a lemon chosen."""
    if key == "o":
        return where, (found[2] or found[1].lemons[0]).channel, None
    far = bool(found[1].lemons and found[1].lemons[0].grove)
    if key in VERBS or (far and key in FAR_VERBS):
        return _edit(where, key, blocks, arrangement, found)
    if far:
        return _cancelled(where, f"{key} is none of x, which removes it from this view, l or o")
    return _cancelled(where, f"{key} is none of r s a p g t c, which edit, or o, which jumps")


def choose_tree(
    where: keys.Where, letter: str, blocks: abc.Sequence[Block], arrangement: Arrangement
) -> keys.Where:
    """*where* with the first lemon on the zoomed block's tree *letter* chosen, as a click on a
    tree chooses it in select mode, whatever was chosen before.
    """
    zoomed = _block(blocks, where.block)
    tree = keys.tree_at(zoomed, arrangement, letter) if zoomed else None
    if zoomed is None or tree is None:
        return dataclasses.replace(where, note=f"no tree {letter} here")

    return dataclasses.replace(
        _cleared(where), digits="", selected_tree=letter, selected_lemon=tree.lemons[0].channel
    )


def _renumbering(
    where: keys.Where, key: str, blocks: abc.Sequence[Block], arrangement: Arrangement
) -> Step:
    """`[` and `]` move the zoomed block's group to the number before or after its own."""
    block = _block(blocks, where.block)
    if block is None:
        return _cancelled(where, "type a block number first, or / to search")
    if not block.name:
        return _cancelled(where, "lemons in no group have no number to change")

    editing = dataclasses.replace(where, editing="earlier" if key == "[" else "later")
    return editing, "", picking.target(editing, blocks, arrangement, block, None)


def _choosing(
    where: keys.Where, key: str, blocks: abc.Sequence[Block], arrangement: Arrangement
) -> Step:
    if key == "escape":
        return keys.Where(block=where.block, digits=where.block, pan=where.pan), "", None
    if key == "backspace":
        return _back(where), "", None
    if key in ("slash", "/"):
        return keys.Where(search="", pan=where.pan, selecting=True), "", None

    single = len(key) == 1
    if keys.half_typed(where):
        if not (single and key.isdigit()):
            return _cancelled(where, f"no block {where.digits}")
        if not any(b.digit.startswith(where.digits + key) for b in blocks):
            return _cancelled(where, f"no block {where.digits + key}")

    if key in ("[", "]") and not where.comma:
        return _renumbering(where, key, blocks, arrangement)

    found = choice.chosen(where, blocks, arrangement)
    if key == "enter" and not where.comma:
        if found is None:
            return _cancelled(where, "no tree or lemon to jump to")
        return where, (found[2] or found[1].lemons[0]).channel, None
    if key in ("up", "down") and found and found[2]:
        return _neighbor(where, found[1], found[2], 1 if key == "down" else -1), "", None
    if single and key.isdigit() and not (where.tree or where.comma):
        jumped, _ = keys.step(
            _cleared(dataclasses.replace(where, selecting=False)), key, blocks, arrangement
        )
        if jumped.note:
            return _cancelled(where, jumped.note)
        return dataclasses.replace(jumped, selecting=True, pan=where.pan), "", None
    if found and single and key.isalpha():
        return _verb(where, key, blocks, arrangement, found)
    if found and key == ",":
        return _cancelled(where, "a comma starts a tree's letter: backspace first")
    if where.tree and not where.number and not (key.isdigit() or key in (".", "$")):
        return _cancelled(where, "a tree's letter after a dot takes the lemon's place")

    return _tree_keys(where, key, blocks, arrangement)


def step(
    where: keys.Where,
    key: str,
    blocks: abc.Sequence[Block],
    arrangement: Arrangement,
    select_key: str = DEFAULT_KEY,
) -> Step:
    """`keys.step`, with select mode on top: *select_key* enters it, and again or `esc` leaves."""
    where = dataclasses.replace(where, note="")
    if key == select_key and not where.editing and where.search is None:
        if where.selecting:
            return keys.Where(block=where.block, digits=where.block, pan=where.pan), "", None
        return (
            dataclasses.replace(
                where, selecting=True, dot=False, comma=False, whole=False, tree="", number=""
            ),
            "",
            None,
        )
    if where.editing:  # its dialog has the keys; the grove waits for it to finish
        return where, "", None
    if where.search is not None and where.selecting:
        return _searched(where, key, blocks, arrangement)
    if where.selecting and where.search is None:
        return _choosing(where, key, blocks, arrangement)
    return (*keys.step(where, key, blocks, arrangement), None)
