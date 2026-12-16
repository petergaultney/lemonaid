"""The mouse and the inbox key, set on the running tmux server and never in ~/.tmux.conf."""

import re
import shlex
import typing as ty

from ... import tmux

INBOX_KEY = "l"
_TMUX_DEFAULT = "last-window"
_TOGGLE = ("run-shell", "lemonaid tmux scratch")


class Bound(ty.NamedTuple):
    press: str  # how a person presses it, or "" when the user has their own use for the key
    before: str | None  # what the key did, or None when it was not changed


def bound_to(key: str, listed: str) -> str:
    """What *key* does after the prefix, in what `tmux list-keys -T prefix` printed; "" for nothing.
    A repeatable binding starts with `-r`.

    The whole table is read because some tmux versions print nothing when asked for one key.
    """
    found = re.search(rf"^bind-key\s+(-r\s+)?-T prefix\s+{re.escape(key)}\s+(.*)$", listed, re.M)
    return ("-r " if found[1] else "") + found[2].strip() if found else ""


def _bound_now(socket: str | None = None) -> str:
    return bound_to(INBOX_KEY, tmux.run(["list-keys", "-T", "prefix"], socket).stdout)


def opens_inbox(bound: str) -> bool:
    """Whether *bound* is exactly what `bind` sets, rather than the user's own variation."""
    try:
        return tuple(shlex.split(bound)) == _TOGGLE
    except ValueError:
        return False


def prefix() -> str:
    """The server's prefix as a person reads it: `Ctrl-b` for tmux's `C-b`."""
    key = tmux.run(["show-options", "-gv", "prefix"]).stdout.strip() or "C-b"
    return key.replace("C-", "Ctrl-", 1).replace("M-", "Alt-", 1)


def bind() -> Bound:
    """Put the inbox on its key if that is unbound or still does what tmux ships with."""
    press = f"{prefix()} then {INBOX_KEY}"
    bound = _bound_now()
    if opens_inbox(bound):
        return Bound(press, None)

    if bound not in ("", _TMUX_DEFAULT):
        return Bound("", None)

    tmux.run(["bind-key", INBOX_KEY, *_TOGGLE])
    return Bound(press, bound)


def restore(before: str, socket: str) -> None:
    """Give the key back what it did *before*, unless someone has bound it again since."""
    if not opens_inbox(_bound_now(socket)):
        return

    tmux.run(
        ["bind-key", INBOX_KEY, _TMUX_DEFAULT] if before else ["unbind-key", INBOX_KEY], socket
    )


def mouse_on(session: str) -> None:
    tmux.run(["set-option", "-t", f"={session}:", "mouse", "on"])
