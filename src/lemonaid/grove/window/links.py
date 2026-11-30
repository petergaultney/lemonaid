"""Opening a link a page asks the window to open."""

import subprocess
import sys

from ...log import get_logger

_log = get_logger("grove.window.links")

_OPENER = ["open"] if sys.platform == "darwin" else ["xdg-open"]
_SCHEMES = ("https://", "http://", "mailto:", "obsidian://")  # what the page's own sanitizer allows


def open_link(url: str) -> None:
    """Hand *url* to the system opener, which knows which app owns its scheme; any other scheme is refused."""
    if not url.startswith(_SCHEMES):
        _log.warning("not opening %r", url)

        return

    try:
        subprocess.Popen([*_OPENER, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        _log.warning("could not open %s with %s: %s", url, _OPENER[0], e)


class LinkApi:
    """What a remote window offers its pages: only the link opener, run on this machine."""

    def open_link(self, url: str) -> None:
        open_link(url)
