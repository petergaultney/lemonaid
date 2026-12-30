"""Hand a link or a file to the system, which knows which app owns it.

Python's `webbrowser` gives an `obsidian://` link to the browser instead of Obsidian.
"""

import subprocess
import sys

from .log import get_logger

_log = get_logger("system_open")

_OPENER = "open" if sys.platform == "darwin" else "xdg-open"


def _launched(target: str) -> subprocess.Popen[bytes] | None:
    try:
        return subprocess.Popen(
            [_OPENER, target],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,  # an app it runs itself outlives this terminal
        )
    except OSError as e:
        _log.warning("could not open %s with %s: %s", target, _OPENER, e)
        return None


def start(target: str) -> None:
    """Open *target* without waiting to hear whether that worked."""
    _launched(target)


def succeeded(target: str, within: float | None = None) -> bool:
    """Open *target* and say whether the opener could. Where it knows no desktop, `xdg-open` runs
    the app itself and lasts as long as it does, so one still running after *within* seconds, if
    given, counts as having opened it.
    """
    opener = _launched(target)
    if opener is None:
        return False

    try:
        code = opener.wait(within)
    except subprocess.TimeoutExpired:
        return True

    if code:
        _log.warning("%s could not open %s: exit %d", _OPENER, target, code)
    return code == 0
