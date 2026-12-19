"""Carry out a toss the user has confirmed, wherever they confirmed it: in `place toss`'s
prompt, or in the grove's menu."""

import typing as ty
from collections import abc
from pathlib import Path

from ..config import Config
from . import audit, self_install, target, teardown


class Committed(ty.NamedTuple):
    refused: str  # nothing was closed
    error: str | None  # teardown started and failed


def _more_to_lose(planned: target.TossTarget, confirmed: abc.Mapping[Path, list[str]]) -> str:
    new = [
        reason
        for place in planned.places
        for reason in teardown.concerns(place)
        if reason not in confirmed.get(place.directory, [])
    ]
    if not new:
        return ""

    return f"There is more to lose than you confirmed ({'; '.join(new)}); nothing was closed."


def commit(
    config: Config,
    key: str | None,
    planned: target.TossTarget,
    confirmed: abc.Mapping[Path, list[str]],
    flags: abc.Sequence[str],
    unattended: bool,
    closed_ok: bool,
) -> Committed:
    """Toss *planned* as long as it would still discard only what was confirmed: the same layout
    (see `target.changed_since`) and no unfinished work beyond *confirmed*, the concerns shown
    for each directory."""
    place = planned.place

    def record(outcome: str, reason: str = "", who: audit.Caller = {}) -> None:  # noqa: B006
        audit.record(
            "toss",
            outcome,
            key=(place.key if place else "") or key or "",
            directory=str(place.directory) if place else "",
            session=planned.session,
            flags=flags,
            reason=reason,
            who=who,
        )

    refusal = (
        target.changed_since(config, key, planned, unattended=unattended, closed_ok=closed_ok)
        or _more_to_lose(planned, confirmed)
        or self_install.editable_install_refusal(planned)
    )
    if refusal:
        record("refused", refusal)
        return Committed(refusal, None)

    # Recorded before teardown starts: a toss run from inside its own target is killed by it.
    who = audit.caller()
    record("tearing-down", who=who)
    error = teardown.toss(
        planned.session, planned.places, planned.partial, requester=audit.requester(who)
    )
    if error:
        record("failed", error)
    return Committed("", error)
