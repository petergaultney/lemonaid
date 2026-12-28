"""Ending lemons from the grove's menu: one lemon, or with its tree, which tosses the places left
with no other lemon too. Nothing is refused that the user's confirm can force: the confirm lists
each lemon and place, and what a plain `lemon end` or `place toss` would have stopped at.
"""

import json
from collections import abc

from ...config import Config
from ...inbox import db
from ...launch.end import tree
from ...places import toss_forced
from ..tui import picking
from ..tui.frame import Grove

ACTIONS = ("end", "end_tree")


def _targets(grove: Grove, digit: str, key: str, channel: str) -> list[str] | str:
    """The lemons a menu on lemon *channel*, or with none on tree *key*, ends; or why none."""
    block = next((b for b in grove.blocks if b.digit == digit), None)
    found = next((t for t in block.trees if t.key == key), None) if block else None
    if found is None or (channel and not any(m.channel == channel for m in found.lemons)):
        return "that lemon is gone"
    if problem := picking.refusal("end", found):
        return problem

    return [channel] if channel else [m.channel for m in found.lemons]


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _lemon_line(member: tree.Member, live_children: abc.Sequence[str]) -> str:
    if member.status == tree.NO_BRIEF:
        return f"{member.name} (no brief: it can't be ended)"

    notes = [
        *([f"Status {member.status}"] if member.status != "done" else []),
        *([f"its live children stay: {', '.join(live_children)}"] if live_children else []),
    ]
    return member.name + (f" ({'; '.join(notes)})" if notes else "")


def _place_lines(shown: dict) -> list[str]:
    if shown["refusal"]:
        return [f"{shown['key']}: can't be tossed: {shown['refusal']}"]

    released = ", ".join(shown["released"]) or "no directory"
    return [
        f"{shown['key']}: closes {shown['session'] or 'no session'}, releases {released}",
        *(f"  a plain toss would refuse: {r}" for r in shown["reasons"]),
        *(f"  {w}" for w in shown["warnings"]),
    ]


def _plan(config: Config, targets: abc.Sequence[str], with_trees: bool) -> dict:
    with db.connect() as conn:
        ending = tree.members(conn, targets, with_trees)
        sessions = tree.sessions(conn, ending)
        children = {
            m.lemon_id: [] if with_trees else tree.live_children(conn, m.lemon_id) for m in ending
        }
    places = [toss_forced.preview(config, session) for session in sessions]
    return {
        "ending": ending,
        "places": places,
        "children": children,
        "confirm": json.dumps(
            {
                "lemons": [[m.lemon_id, m.status] for m in ending],
                "places": [p.shown for p in places],
            }
        ),
    }


def info(grove: Grove, config: Config, action: str, digit: str, key: str, channel: str) -> dict:
    """What the confirm shows, one line each, and the *confirm* that `make` is given back."""
    targets = _targets(grove, digit, key, channel)
    if isinstance(targets, str):
        return {"problem": targets}

    try:
        planned = _plan(config, targets, action == "end_tree")
    except LookupError as error:
        return {"problem": str(error)}

    ending, places = planned["ending"], planned["places"]
    tossing = f", and toss {_plural(len(places), 'place')}" if places else ""
    back = (
        "You can try to bring each lemon and its place back with"
        " lemonaid lemon resume <lemon> --recreate. That won't restore work lost when a place is"
        " removed"
        + (", such as what is flagged below." if any(p.shown["reasons"] for p in places) else ".")
        if places
        else "You can try to bring it back with lemonaid lemon resume <lemon> --recreate."
    )
    return {
        "problem": "",
        "what": f"End {_plural(len(ending), 'lemon')}{tossing}? {back}",
        "lines": [
            *(_lemon_line(m, planned["children"][m.lemon_id]) for m in ending),
            *(line for p in places for line in _place_lines(p.shown)),
        ],
        "confirm": planned["confirm"],
    }


def _toss(config: Config, place: toss_forced.Preview, gone: abc.Sequence[tree.Member]) -> str:
    """Toss *place* unless a live lemon is in it now: one of the lemons that didn't end,
    or one that arrived meanwhile, even during an earlier toss."""
    key = place.shown["key"]
    with db.connect() as conn:
        empty = key in tree.sessions(conn, gone)
    if not empty:
        return f"{key}: not tossed: a lemon in it is still live"

    return f"{key}: " + (toss_forced.toss(config, place) or "tossed")


def make(
    grove: Grove, config: Config, action: str, digit: str, key: str, channel: str, confirm: str
) -> str:
    """End and toss what *confirm* (`info`'s) names, as long as it is still what would be; one
    line saying what happened to each."""
    targets = _targets(grove, digit, key, channel)
    if isinstance(targets, str):
        return targets

    try:
        planned = _plan(config, targets, action == "end_tree")
    except LookupError as error:
        return str(error)

    if planned["confirm"] != confirm:
        return "What it would end changed since you confirmed; nothing was ended. Open it again."

    with db.connect() as conn:
        ended = [tree.end(conn, config, m, "user") for m in planned["ending"]]
    gone = [e.member for e in ended if e.ok]
    tossed = [_toss(config, place, gone) for place in planned["places"]]
    return "; ".join([*(e.said for e in ended), *tossed])
