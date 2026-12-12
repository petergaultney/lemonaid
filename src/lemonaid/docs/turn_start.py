"""Docs at a turn's start, for a harness that can add a lemon's context only there.

A session's context window begins at its first turn, at a turn whose transcript differs
from the last one's (a reset, or a compaction that started a new transcript), and after a
`restart`, which the harness sends after a compaction or a failed turn. That turn is given every doc of the lemon's packages. Any
other turn is given only the package docs its window lacks (a package the lemon joined,
a doc added or changed since), and the docs whose `prompt` triggers match the user's
message. What a turn is given stays in the conversation, so it is not given again until
the window ends.
"""

from pathlib import Path

from ..config import Config
from . import begin, compose, index, lemons, offers, paths, triggers, window

INDEX_MAX_AGE = 60.0  # seconds a turn trusts the index before rebuilding it


def _facts(cwd: Path, config: Config) -> dict:
    return {
        "cwd": str(cwd),
        "on_default_branch": lemons.on_default_branch(config.docs.default_branch_check, cwd),
    }


def _source(state: dict) -> str:
    if not state["window"]:
        return "startup"

    return "compact" if state.get("compacted") else "clear"


def turn(data: dict, config: Config, base: dict) -> compose.Outcome:
    """What the turn *data* describes is given: its `transcript`, `cwd` and `prompt`, the
    user's message."""
    harness, session = base["harness"], base["session"]
    docs = index.recent(config.docs.roots, paths.index(), INDEX_MAX_AGE)
    text = lemons.attached_brief(harness, session)
    transcript = str(data.get("transcript") or "")
    with window.opened(harness, session) as state:
        began = (
            not state["window"] or state.get("compacted") or state.get("transcript") != transcript
        )
        facts = _facts(Path(data.get("cwd") or Path.home()), config) if began else state["lemon"]
        lemon = lemons.Lemon(
            Path(facts["cwd"]),
            text,
            facts["on_default_branch"],
            *lemons.kin(lemons.lemon_id(text)),
            harness,
        )
        mode = base["mode"] if began else state["mode"] or base["mode"]
        chosen = offers.packages(docs, lemon, mode)
        if began:
            source = _source(state)
            window.begin(state, source, mode, chosen.given + chosen.shadow)
            state.update(lemon=facts, transcript=transcript, compacted=False)
        else:
            window.joined(state, chosen.given + chosen.shadow)
        base = {**base, "window": state["window"], "mode": mode}
        opened = (
            [
                {
                    **base,
                    "kind": "window",
                    "source": source,
                    "cwd": facts["cwd"],
                    "packages": state["packages"],
                    "shadow": not chosen.given,
                }
            ]
            if began
            else []
        )
        given = compose.compose(
            state,
            base,
            [
                *offers.members(
                    docs, chosen, lambda doc, shadow: begin.changed(state, doc, shadow)
                ),
                *offers.triggered(
                    docs,
                    triggers.Action(prompt=str(data.get("prompt") or "")),
                    lemon,
                    mode,
                    refusable=False,
                ),
            ],
            None,
        )
    return compose.Outcome([*opened, *given.entries], given.context())


def restart(harness: str, session: str) -> None:
    """Begin *session*'s next window at its next turn: after a compaction, whose summary may
    have dropped what the window was given, or a failed turn, whose prompt may never have
    reached the model."""
    with window.opened(harness, session) as state:
        state["compacted"] = True
