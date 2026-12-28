"""One screenful of the grove: the scene for where the keys have taken it, with its title and prompt."""

import dataclasses
import math
import typing as ty
from collections import Counter, abc

from rich.text import Text

from ... import grove_name
from ...inbox import badges, db
from ..draw import (
    bars,
    block_scene,
    canvas,
    card,
    colors,
    lemon_list,
    refusal,
    scene_parts,
    scenes,
    trees,
)
from ..layout.arrange import Arrangement
from ..model import Block
from . import keys, picking, select_view, selecting


@dataclasses.dataclass(frozen=True)
class Grove:
    blocks: tuple[Block, ...]
    arrangement: Arrangement
    saved: dict[str, ty.Any]  # the layout *arrangement* was made from, as `arrange` keeps it
    # Each lemon's inbox card lines, by channel, for select mode
    cards: abc.Mapping[str, tuple[Text, ...]] = dataclasses.field(default_factory=dict)
    # Each lemon's inbox row, by channel, as this was loaded (`live.preview` alone keeps them)
    rows: abc.Mapping[str, db.Notification] = dataclasses.field(default_factory=dict, compare=False)


def summary(grove: Grove) -> str:
    lemons = [
        lemon
        for block in grove.blocks
        for tree in block.trees
        for lemon in tree.lemons
        if not lemon.offline
    ]
    working = sum(lemon.working for lemon in lemons)
    trees = sum(len(block.trees) for block in grove.blocks)
    unread = sum(lemon.unread and lemon.counts_unread for lemon in lemons)
    return f"{len(lemons)} lemons on {trees} trees · {working} mid-turn" + (
        f" · {unread} unread" if unread else ""
    )


def attention(grove: Grove) -> Text:
    return badges.fixed(
        Counter(
            lemon.status
            for block in grove.blocks
            for tree in block.trees
            for lemon in tree.lemons
            if not lemon.offline
        )
    )


class _Prompt(ty.NamedTuple):
    line: str
    color: str
    key: str = ""  # the key typed so far, drawn ahead of *line* in *key_color*
    key_color: str = ""
    label: str = ""  # the key's block's name, drawn between the key and *line* in *key_color*


def _label(block: Block) -> str:
    return block.name or "no group"


def _prompt(
    where: keys.Where, grove: Grove, select_key: str, refused: bool = False
) -> _Prompt | tuple[str, str]:
    block = next((b for b in grove.blocks if b.digit == where.block), None)
    selects = (
        f" · {select_view.key_name(select_key)} selects, to see and edit" if select_key else ""
    )
    if where.note:
        return where.note, colors.ALERT if refused else colors.WARN
    if chosen := select_view.prompt(where, grove.blocks, grove.arrangement, select_key):
        return chosen, colors.TEXT
    if picked := picking.prompt(where, grove.blocks):
        return picked, colors.TEXT
    if where.search is not None:
        found = keys.matches(grove.blocks, where.search)
        if not where.search:
            return "/ type a Brief-ID, a session or a name · esc cancels", colors.TEXT
        if not found:
            return f"/{where.search}  no match · esc cancels", colors.TEXT
        chosen = found[where.chosen % len(found)]
        if chosen.lemon.jump_problem:
            return f"no jump: {chosen.lemon.jump_problem}", colors.WARN

        blocks = len({m.block.digit for m in found})
        letter = grove.arrangement.trees[(chosen.block.name, chosen.tree.key)].letter
        return (
            f"/{where.search}  {len(found)} match{'es' * (len(found) > 1)} in {blocks} block{'s' * (blocks > 1)}"
            f" · {chosen.lemon.brief_id or chosen.lemon.name} on {chosen.block.digit}{letter}"
            " · enter jumps · ↑↓ choose · esc cancels",
            colors.TEXT,
        )
    if block and (where.dot or where.comma):
        return _Prompt(
            "type the tree's letter · esc or backspace backs out",
            colors.TEXT,
            f"{block.digit}{'.' * where.dot}{',' * where.comma}",
            block.color,
            _label(block),
        )
    if block and where.tree:
        what = "letter" if where.number else "place on the tree, 1 to 9, or 0 and a letter past 9"
        return _Prompt(
            f"type the lemon's {what} · esc or backspace backs out",
            colors.TEXT,
            f"{block.digit}.{where.tree}{where.number}",
            block.color,
            _label(block),
        )
    if block:
        longer = [
            b.digit
            for b in grove.blocks
            if b.digit != where.block and b.digit.startswith(where.block)
        ]
        more = f"  (another digit: {', '.join(longer)})" if longer else ""
        return _Prompt(
            f"a letter jumps to a tree's first lemon, l the lead's, a comma and a letter a tree past the 25th, a dot, a letter and a place the others{selects}{more}",
            colors.TEXT,
            block.digit,
            block.color,
            _label(block),
        )
    return "type a block number, or / to search · ? keys · esc closes", colors.MUTED


def _picked(grove: Grove, where: keys.Where) -> scene_parts.Highlight | None:
    tree = next(
        (
            tree
            for block in grove.blocks
            if block.digit == where.block
            for tree in block.trees
            if tree.key == where.picked_tree
        ),
        None,
    )
    if tree is None:
        return None

    channels = frozenset(lemon.channel for lemon in tree.lemons)
    edited = where.picked_lemon or lemon_list.session(tree)
    return scene_parts.Highlight(channels, where.picked_lemon or tree.lemons[0].channel, edited)


def clamp_pan(grove: Grove, where: keys.Where, width: int, height: int) -> keys.Where:
    """*where* with its pan no further than the grove's edges allow on a screen this size."""
    view = scene_parts.grove_view((width, height), grove.arrangement, where.pan)
    pan = (view.left, view.top)
    return where if pan == where.pan else dataclasses.replace(where, pan=pan)


# Where each zoomed block's lemon lists went, by (block digit, screen width, height), then tree.
Lists = dict[tuple[str, int, int], dict[str, block_scene.Spot]]


def render(
    grove: Grove,
    where: keys.Where,
    width: int,
    height: int,
    phase: float,
    lists: Lists | None = None,
    big_trees: bool = False,
    flipped: bool = False,
    select_key: str = selecting.DEFAULT_KEY,
    card_shown: bool = True,
    flashed: tuple[str, ...] = (),
    refused: refusal.Refusal | None = None,
    named: grove_name.GroveName = grove_name.UNNAMED,
) -> canvas.Canvas:
    """The grove's picture for *where*. With *lists*, a zoomed block's lemon lists stay where they
    were drawn last time while they cover no more than they did then. *big_trees* lets a zoomed
    block's trees grow past a grown tree's size. *flipped* shows the lists' other page, or in the grove view each tree's stats.
    *select_key* is the key that leaves select mode, for its prompt; *card_shown* draws the
    chosen lemon's card in it. *flashed* is the click target, as (digit, letter), of a tree to
    flash because it couldn't move. *refused* is a drag that couldn't drop where it is: it is
    drawn red there, and the prompt's note with it. *named* is the grove's name and color, for
    its title row.
    """
    picture = canvas.blank(width, height)
    if not scene_parts.fits(picture):
        return picture

    found = keys.matches(grove.blocks, where.search) if where.search else []
    highlight = (
        scene_parts.Highlight(
            frozenset(m.lemon.channel for m in found),
            found[where.chosen % len(found)].lemon.channel,
        )
        if found
        else None
    )
    highlight = (
        _picked(grove, where)
        or select_view.highlight(where, grove.blocks, grove.arrangement)
        or highlight
    )
    found_blocks = {m.block.digit for m in found}
    zoom = where.block or (next(iter(found_blocks)) if len(found_blocks) == 1 else "")
    block = next((b for b in grove.blocks if b.digit == zoom), None)
    if block:
        drawn = block_scene.zoomed(
            picture,
            block,
            grove.arrangement,
            phase,
            highlight,
            where.tree.lower() or (where.selected_tree if where.selecting else ""),
            None if lists is None else lists.setdefault((block.digit, width, height), {}),
            math.inf if big_trees else trees.GROWN,
            flipped,
            "$" if where.selecting else "",
        )
        carded = select_view.carded(where, grove.blocks, grove.arrangement)
        if card_shown and carded and carded[0].key in drawn:
            tree, lemon = carded
            card.draw(
                picture,
                drawn[tree.key],
                grove.cards.get(lemon.channel, ()),
                select_view.card_title(where, grove.blocks, grove.arrangement, lemon),
                colors.LEMON,
            )
    else:
        scenes.overview(
            picture, grove.blocks, grove.arrangement, phase, highlight, where.pan, flipped
        )
    panning = not block and scene_parts.pans(picture, grove.arrangement)
    bars.title(
        picture,
        summary(grove),
        (
            "SELECT · letter chooses · enter jumps · "
            if where.selecting
            else "digit zooms · letter jumps · "
            + (f"{select_view.key_name(select_key)} selects · " if select_key else "")
        )
        + "/ searches · "
        + ("arrows pan · ⇧1-8 compass · " if panning else "")
        + "? keys · space closes",
        attention(grove),
        named,
    )
    bars.prompt(picture, *_Prompt(*_prompt(where, grove, select_key, refused is not None)))
    if flashed:
        bars.flash(picture, flashed)
    if refused:
        view = (
            scene_parts.block_view(picture, grove.arrangement, block)
            if block
            else scene_parts.grove_view((width, height), grove.arrangement, where.pan)
        )
        refusal.tint(picture, refused, view)
    if where.selecting:
        bars.select_frame(picture)
    return picture
