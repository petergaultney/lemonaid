"""Opening a link a page asks the window to open."""

from ... import system_open
from ...log import get_logger

_log = get_logger("grove.window.links")

_SCHEMES = ("https://", "http://", "mailto:", "obsidian://")  # what the page's own sanitizer allows


def open_link(url: str) -> None:
    """Hand *url* to the system opener, unless its scheme is one no page may link to."""
    if not url.startswith(_SCHEMES):
        _log.warning("not opening %r", url)

        return

    system_open.start(url)


class LinkApi:
    """What a remote window offers its pages: only the link opener, run on this machine."""

    def open_link(self, url: str) -> None:
        open_link(url)
