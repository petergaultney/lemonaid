"""Keeping other groves' lemons here, following their trees and blocks, and removing either.

Each change is to what this machine shows (`selections`), so the other grove, its briefs and its
groups stay as they are.
"""

import typing as ty
from collections import abc

from .. import groups
from ..inbox import db
from . import embedded, selections
from .find import Found
from .selections import Kind

_LABELS: dict[Kind, str] = {
    "lemon": "Show current selection",
    "tree": "Follow this tree",
    "block": "Follow this block",
}


class Offer(ty.NamedTuple):
    kind: Kind
    label: str
    problem: str  # why it can't be chosen, or ""


def shown() -> tuple[embedded.Embedded | embedded.Gone, ...]:
    with db.connect() as conn:
        return embedded.read(conn)


def _lasting(lemons: abc.Sequence[Found], kind: Kind) -> str:
    """Why *kind* can't be chosen for *lemons*, or ""."""
    missing = [f.name for f in lemons if embedded.of_lemon(f, kind, "") is None]
    if not missing:
        return ""
    if kind == "lemon":
        return f"{', '.join(missing)}: no brief, so nothing here can keep to it"
    return f"{lemons[0].remote.name} needs a newer lemonaid to be followed"


def offers(chosen: Found, selected: abc.Sequence[Found]) -> list[Offer]:
    """What can be shown here: the *selected* lemons, else the *chosen* one, or its tree or block."""
    lemons = {"lemon": selected or [chosen], "tree": [chosen], "block": [chosen]}
    return [
        Offer(
            kind,
            label + (f" ({len(selected)} lemons)" if kind == "lemon" and len(selected) > 1 else ""),
            _lasting(lemons[kind], kind),
        )
        for kind, label in _LABELS.items()
    ]


def group_names() -> list[str]:
    """The groups that show something: a member, or another grove's lemons."""
    with db.connect() as conn:
        holding = {s.group_uid for s in selections.listed(conn)}
        return [g.name for g in groups.store.all_groups(conn) if g.members or g.uid in holding]


def _group_uid(conn, name: str) -> str:
    if not name.strip():
        return ""

    try:
        return groups.store.find(conn, name).uid
    except LookupError:
        return groups.store.create(conn, name).uid


def choose(chosen: Found, selected: abc.Sequence[Found], kind: Kind, group: str) -> str:
    """Show it in the local *group*, made if there is none, or in no group for ""; what happened."""
    lemons = (selected or [chosen]) if kind == "lemon" else [chosen]
    if problem := _lasting(lemons, kind):
        return problem

    try:
        with db.connect() as conn:
            uid = _group_uid(conn, group)
            wanted = [s for f in lemons if (s := embedded.of_lemon(f, kind, uid))]
            selections.add(conn, wanted)
    except groups.store.GroupError as error:
        return str(error)

    what = f"{len(wanted)} lemons" if len(wanted) > 1 else wanted[0].label
    where = f'in "{group.strip()}"' if uid else "in no group"
    return f"{'showing' if kind == 'lemon' else 'following'} {what} {where}"


def remove(ids: abc.Container[str], channels: abc.Container[str]) -> str:
    """End the choices with these `Selection.id`s, which a view showed the lemons on *channels* by.
    One shown by following its tree or block ends that whole follow."""
    with db.connect() as conn:
        ended = [s for s in selections.listed(conn) if s.id in ids]
        for selection in ended:
            selections.remove(conn, selection)
    if not ended:
        return "that is no longer shown here"

    still = [each for each in shown() if each.channel in channels]
    names = ", ".join(s.label if s.kind == "lemon" else f"the {s.kind} {s.label}" for s in ended)
    left = f"; still shown by following the {still[0].by.kind} {still[0].by.label}" if still else ""
    return f"removed {names} from this view{left}"
