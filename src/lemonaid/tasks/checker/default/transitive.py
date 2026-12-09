"""The default checker's rule for a `merge` Status that belongs to another lemon's PR, such
as a parent mirroring its children's ready PRs.

A brief that owns any open PR isn't judged here, since its `merge` may be about that one.
The challenge goes out on one task the brief holds, the first by ID that isn't awaiting its
completion check, so a brief holding several gets one message.
"""

from .. import checker_input, protocol
from . import settings


def _known(view: checker_input.View, brief: str, field: str) -> str | None:
    found = view.facts.get(("brief", brief, field))
    return found.value if found is not None and found.availability == "known" else None


def _others(text: str, brief: str) -> list[tuple[str, list[str]]]:
    return [
        (url, owners)
        for url, *owners in (line.split() for line in text.splitlines() if line.strip())
        if owners and brief not in owners
    ]


def claimed(view: checker_input.View, policy: settings.Policy, brief: str) -> list[protocol.Record]:
    checking = set((_known(view, brief, "held_checking") or "").split())
    eligible = [t for t in (_known(view, brief, "held") or "").split() if t not in checking]
    if (
        view.fields.get("lifecycle") == "check"
        or _known(view, brief, "status") != "merge"
        or _known(view, brief, "owned_prs") != ""
        or (eligible and view.subject != min(eligible))
    ):
        return []

    others = _others(_known(view, brief, "others_prs") or "", brief)
    if not others:
        return []

    whose = "; ".join(f"{url} is {', '.join(owners)}'s" for url, owners in others)
    return [
        (
            "challenge",
            view.subject,
            "status-claim",
            "merge transitive " + " ".join(url for url, _ in others),
            "brief",
            brief,
            f"Your brief's Status is `merge`, but no open PR is yours: you specified no task"
            f" naming one and watch none as its author. {whose}. `merge` belongs to the lemon"
            " whose PR it is, even while you hold its task. Clear your Status, or set the one"
            " that says who moves next on your own work.",
        )
    ]
