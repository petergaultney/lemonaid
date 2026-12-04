"""Sticky block digits: a group keeps its block's digit until it has had no live lemon for `HOLD`
seconds (by default), so a group that empties doesn't renumber the groups after it.

A record is `{"digit": int, "live": float}`, by group name, where `live` is when the group last had a
live lemon (refreshed at most once a day, so a refresh doesn't rewrite the layout every time).
"""

from collections import abc
from typing import Any

HOLD = 5 * 86400.0
_REFRESH = 86400.0

Records = dict[str, dict[str, Any]]


def _valid(record: Any, lowest: int) -> bool:
    return (
        isinstance(record, dict)
        and isinstance(record.get("digit"), int)
        and record["digit"] >= lowest
        and isinstance(record.get("live"), int | float)
    )


def assign(
    saved: abc.Mapping[str, Any],
    live: abc.Sequence[str],
    now: float,
    first: int,
    hold: float = HOLD,
) -> Records:
    """The records after a refresh in which the groups *live* (in the inbox's order) have lemons.

    A live group keeps its digit unless an earlier live group holds it; a group with none takes the
    lowest digit above *first* that no record holds. A record of a group with no live lemon is kept
    for *hold* seconds, and its digit stays out of the way.
    """
    lowest = first + 1
    kept: Records = {
        name: dict(record)
        for name, record in saved.items()
        if _valid(record, lowest) and (name in live or now - record["live"] <= hold)
    }
    claimed: set[int] = set()
    needy: list[str] = []
    for name in live:
        record = kept.get(name)
        if record is None or record["digit"] in claimed:
            needy.append(name)
            continue

        claimed.add(record["digit"])
    resting = {n: r for n, r in kept.items() if n not in live and r["digit"] not in claimed}
    taken = claimed | {record["digit"] for record in resting.values()}
    for name in needy:
        digit = next(d for d in range(lowest, lowest + len(taken) + 1) if d not in taken)
        kept[name] = {"digit": digit, "live": now}
        taken.add(digit)

    return {
        **resting,
        **{
            name: {
                "digit": kept[name]["digit"],
                "live": kept[name]["live"] if now - kept[name]["live"] < _REFRESH else now,
            }
            for name in live
        },
    }


def shifted(records: Records, live: abc.Collection[str], name: str, digit: int) -> Records:
    """*records* with group *name* on *digit*: a live group already there trades digits with it,
    and a group with no live lemons loses its record.
    """
    old = records[name]["digit"]
    there = next((n for n, r in records.items() if r["digit"] == digit and n != name), "")
    out = {n: r for n, r in records.items() if n != there or there in live}
    out[name] = records[name] | {"digit": digit}
    if there in live:
        out[there] = records[there] | {"digit": old}
    return out
