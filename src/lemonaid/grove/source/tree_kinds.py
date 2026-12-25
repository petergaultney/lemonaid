"""Which kinds of tree the grove grows: the choice saved with its layout, else the config's."""

from collections import abc
from pathlib import Path
from typing import Any

from ..kinds import choosing
from ..layout import state

_LABELS = {"christmas": "Christmas trees, a mix"}


def saved_choice(saved: abc.Mapping[str, Any]) -> tuple[str, ...]:
    """The names saved in the layout; none when it follows the config. A name this lemonaid
    doesn't know, as one a newer version saved, is left out.
    """
    names = saved.get("kinds", ())
    return tuple(name for name in names if not choosing.unknown((name,)))


def chosen(saved: abc.Mapping[str, Any], configured: abc.Sequence[str]) -> tuple[str, ...]:
    return saved_choice(saved) or tuple(configured)


def choose(names: abc.Sequence[str], where: Path | None = None) -> str:
    """Save *names* as the grove's kinds, or go back to the config's for none; why it can't, or ""."""
    unknown = choosing.unknown(names)
    if unknown:
        return f"no kind of tree is named {', '.join(unknown)}; there are {', '.join(choosing.names())}"

    state.update(
        lambda saved: (
            {k: v for k, v in saved.items() if k != "kinds"}
            | ({"kinds": list(names)} if names else {})
        ),
        where,
    )
    return ""


def choices(configured: abc.Sequence[str]) -> dict[str, Any]:
    """What a settings page offers: every name with its label, the names saved, and the config's."""
    return {
        "names": [[name, _LABELS.get(name, name.capitalize())] for name in choosing.names()],
        "saved": list(saved_choice(state.load())),
        "config": list(configured),
    }
