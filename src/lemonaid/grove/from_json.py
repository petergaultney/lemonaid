"""The grove `as_json` wrote, as a model again: another grove's, drawn from its stand's answer.

The grove may come from another version of lemonaid, so a field it lacks takes a blank and one
unknown here is left out. ValueError for what isn't a grove at all.
"""

import dataclasses
from collections import abc
from typing import Any

from .kinds.citrus import CITRUS
from .kinds.kind import Fruit, Kind
from .layout.arrange import Arrangement, Stump
from .layout.stand import Standing
from .model import WORLD_HEIGHT, WORLD_WIDTH, Block, Lemon, Plot, Tree
from .tui.frame import Grove

_BLANKS = {"str": "", "bool": False, "int": 0, "float": 0.0}


def _known(kind: type, data: abc.Mapping[str, Any]) -> dict[str, Any]:
    return {f.name: data[f.name] for f in dataclasses.fields(kind) if f.name in data}


def _type_name(field: dataclasses.Field) -> str:
    return field.type if isinstance(field.type, str) else getattr(field.type, "__name__", "")


_LEMON_BLANKS = {
    f.name: _BLANKS[_type_name(f)]
    for f in dataclasses.fields(Lemon)
    if f.default is dataclasses.MISSING
}


def _lemon(data: abc.Mapping[str, Any]) -> Lemon:
    """A lemon as seen from here: its jump problems are its own terminal's, and it is opened on
    its stand instead."""
    return Lemon(
        **{
            **_LEMON_BLANKS,
            **_known(Lemon, data),
            "prs": tuple((str(number), str(url)) for number, url in data.get("prs", ())),
            "jump_problem": "",
        }
    )


def _tupled(value: Any) -> Any:
    return tuple(map(_tupled, value)) if isinstance(value, list) else value


def _kind(data: abc.Mapping[str, Any]) -> Kind:
    fields = {name: _tupled(value) for name, value in _known(Kind, data).items()}
    fruit = {name: _tupled(value) for name, value in _known(Fruit, data["fruit"]).items()}
    return Kind(**{**fields, "fruit": Fruit(**fruit)})


def _tree(data: abc.Mapping[str, Any], kinds: abc.Mapping[str, Kind]) -> Tree:
    return Tree(
        data["key"],
        data["label"],
        tuple(_lemon(lemon) for lemon in data["lemons"]),
        bool(data.get("lead")),
        kinds.get(data.get("kind", ""), CITRUS),
        str(data.get("uid", "")),
        str(data.get("grove", "")),
        str(data.get("grove_color", "")),
        tuple(str(at) for at in data.get("grove_at") or ()),
    )


def _path(points: abc.Iterable[abc.Sequence[float]]) -> tuple[tuple[int, int], ...]:
    """A road without the reach past the world's border that the window draws it with."""
    return tuple(
        (round(x), round(y)) for x, y in points if 0 <= x <= WORLD_WIDTH and 0 <= y <= WORLD_HEIGHT
    )


def _arrangement(data: abc.Mapping[str, Any]) -> Arrangement:
    blocks = data["blocks"]
    return Arrangement(
        plots={b["group"]: Plot(**_known(Plot, b["plot"])) for b in blocks},
        open=tuple(Plot(**_known(Plot, plot)) for plot in data.get("open", ())),
        trees={
            (b["group"], t["key"]): Standing(
                *t["spot"], t["letter"], t["label"], t.get("size", 1.0), t.get("bay", -1)
            )
            for b in blocks
            for t in b["trees"]
        },
        stumps={
            b["group"]: tuple(
                Stump(*s["spot"], 0.0, s.get("label", ""), s["key"]) for s in b.get("stumps", ())
            )
            for b in blocks
        },
        roads=tuple(road for points in data.get("roads", ()) if len(road := _path(points)) > 1),
        stream=_path(data.get("stream", ())),
    )


def grove(data: abc.Mapping[str, Any]) -> Grove:
    try:
        kinds = {name: _kind(kind) for name, kind in data.get("kinds", {}).items()}
        blocks = tuple(
            Block(
                b["group"],
                b["digit"],
                b["color"],
                tuple(_tree(t, kinds) for t in b["trees"] if t["lemons"]),
                b.get("home", ""),
                tuple(kinds.values()) or (CITRUS,),
                str(b.get("uid", "")),
            )
            for b in data["blocks"]
        )
        return Grove(blocks, _arrangement(data), {})
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"not a grove this lemonaid can draw: {error!r}") from error
