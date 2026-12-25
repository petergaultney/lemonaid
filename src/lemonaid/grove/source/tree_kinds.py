"""Which kinds of tree the grove grows: the choice saved in `grove-trees.json`, else the config's.

The choice has a file of its own because an older lemonaid still running saves the layout without
the keys it doesn't know.
"""

import json
from collections import abc
from pathlib import Path
from typing import Any

from ...log import get_logger
from ..kinds import choosing
from ..layout import state

_log = get_logger("grove.tree_kinds")
_LABELS = {"christmas": "Christmas trees, a mix"}


def _path() -> Path:
    return state.path().with_name("grove-trees.json")


def saved_choice() -> tuple[str, ...]:
    """The names saved; none when the grove follows the config. A name this lemonaid doesn't know,
    as one a newer version saved, is left out.
    """
    try:
        names = [str(name) for name in json.loads(_path().read_text())["kinds"]]
    except FileNotFoundError:
        return ()
    except (OSError, ValueError, KeyError, TypeError) as error:
        _log.warning("unreadable choice of trees at %s, using the config's: %s", _path(), error)
        return ()

    return tuple(name for name in names if not choosing.unknown((name,)))


def chosen(configured: abc.Sequence[str]) -> tuple[str, ...]:
    return saved_choice() or tuple(configured)


def choose(names: abc.Sequence[str]) -> str:
    """Save *names* as the grove's kinds, or go back to the config's for none; why it can't, or ""."""
    unknown = choosing.unknown(names)
    if unknown:
        return f"no kind of tree is named {', '.join(unknown)}; there are {', '.join(choosing.names())}"

    state.save({"kinds": list(names)}, _path())
    return ""


def choices(configured: abc.Sequence[str]) -> dict[str, Any]:
    """What a settings page offers: every name with its label, the names saved, and the config's."""
    return {
        "names": [[name, _LABELS.get(name, name.capitalize())] for name in choosing.names()],
        "saved": list(saved_choice()),
        "config": list(configured),
    }
