"""From the names in config to the kinds a grove grows, and which of them each tree is."""

import dataclasses
from collections import abc

from ..draw.ground import word_hash
from ..model import Block
from . import citrus, conifers
from .kind import Kind

KINDS = {kind.name: (kind,) for kind in (citrus.CITRUS, *conifers.ALL)}
MIXES = {"christmas": conifers.ALL}
_NAMED = KINDS | MIXES


def names() -> tuple[str, ...]:
    return tuple(_NAMED)


def unknown(chosen: abc.Iterable[str]) -> list[str]:
    return [name for name in chosen if name not in _NAMED]


def kinds(chosen: abc.Iterable[str]) -> tuple[Kind, ...]:
    """The kinds *chosen* names, each once; the lemon tree when it names none."""
    found = dict.fromkeys(kind for name in chosen for kind in _NAMED.get(name, ()))
    return tuple(found) or (citrus.CITRUS,)


def pick(key: str, kinds: abc.Sequence[Kind]) -> Kind:
    """Which of *kinds* the tree called *key* is: the same one always, and once it is bare."""
    return kinds[word_hash(key) % len(kinds)]


def grown(blocks: abc.Iterable[Block], kinds: abc.Sequence[Kind]) -> tuple[Block, ...]:
    """*blocks* with each tree one of *kinds*, picked by its key, so it stays that kind."""
    kinds = tuple(kinds)
    return tuple(
        dataclasses.replace(
            block,
            kinds=kinds,
            trees=tuple(
                dataclasses.replace(tree, kind=pick(tree.key, kinds)) for tree in block.trees
            ),
        )
        for block in blocks
    )
