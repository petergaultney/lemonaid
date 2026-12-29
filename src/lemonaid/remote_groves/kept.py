"""Keeping other groves' lemons here, following their trees and blocks, and removing either.

Each change is to what this machine shows (`selections`), so the other grove, its briefs and its
groups stay as they are.
"""

import dataclasses
import typing as ty
from collections import abc

from .. import groups
from ..inbox import db
from . import embedded, find, selections, snapshots
from .find import Found
from .selections import Kind

CHANGED = "that has changed on its grove: look again, then choose"


class Chosen(ty.NamedTuple):
    said: str
    done: bool = False


def shown() -> tuple[embedded.Embedded | embedded.Gone, ...]:
    with db.connect() as conn:
        return embedded.read(conn)


def problem(found: Found, kind: Kind) -> str:
    """Why *found*, or its tree or block, can't be shown here, or ""."""
    if embedded.of_lemon(found, kind, "") is not None:
        return ""
    if kind == "lemon":
        return f"{found.name}: no brief, so nothing here can keep to it"
    return f"{found.remote.name} needs a newer lemonaid to be followed"


def group_names() -> list[str]:
    """The groups that show something: a member, or another grove's lemons."""
    with db.connect() as conn:
        holding = selections.groups_in_use(conn)
        return [g.name for g in groups.store.all_groups(conn) if g.members or g.uid in holding]


def _group_uid(conn, name: str) -> str:
    if not name.strip():
        return ""

    try:
        return groups.store.find(conn, name).uid
    except LookupError:
        return groups.store.create(conn, name).uid


def choose(found: Found, kind: Kind, group: str) -> Chosen:
    """Show *found*, or its tree or block, in the local *group*, made if there is none, or in no
    group for ""; what happened, and whether it is shown."""
    if find.again(snapshots.read(), found) is None:
        return Chosen(CHANGED)

    wanted = embedded.of_lemon(found, kind, "")
    if wanted is None:
        return Chosen(problem(found, kind))

    try:
        with db.connect() as conn:
            uid = _group_uid(conn, group)
            selections.add(conn, [dataclasses.replace(wanted, group_uid=uid)])
    except groups.store.GroupError as error:
        return Chosen(str(error))

    where = f'in "{group.strip()}"' if uid else "in no group"
    verb = "showing" if kind == "lemon" else "following"
    return Chosen(f"{verb} {wanted.label} {where}", done=True)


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
