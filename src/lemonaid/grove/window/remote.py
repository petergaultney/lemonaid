"""`lemonaid grove window remote`: other machines' web groves (`stand serve`), each in a window of
its own, one shown at a time.

Each window shows its server's own pages, as a browser does, so they are always the server's
version: a lemon's page opens in the same window, and its `grove` link comes back. A link in a page
is opened on this machine: a web link in the browser, an `obsidian://` link in Obsidian. Switching
groves (the prefix and then `g`, or the Groves menu) shows the next grove's window in the place of
the one shown, which is hidden rather than closed, so its page, its open stream and its cookie stay
as they were.
"""

import functools
import urllib.parse
from collections import abc

import webview
from webview import menu

from . import links


class _GroveApi(links.LinkApi):
    def __init__(self, next_grove: abc.Callable[[], bool]) -> None:
        self._next_grove = next_grove

    def next_grove(self) -> bool:
        """Whether there was another grove to show."""
        return self._next_grove()


def _show(windows: abc.Sequence[webview.Window], shown: list[int], at: int) -> bool:
    """*shown* holds the index of the window shown now."""
    if len(windows) < 2 or at == shown[0]:
        return False

    now, then = windows[shown[0]], windows[at]
    then.move(now.x, now.y)
    then.resize(now.width, now.height)
    then.show()
    now.hide()
    shown[0] = at
    return True


def _close_all(windows: abc.Sequence[webview.Window], closing: list[bool]) -> None:
    """Closing the grove shown closes the hidden ones too, which would otherwise keep running; each
    of those closing calls this again."""
    if closing[0]:
        return

    closing[0] = True
    for window in windows:
        window.destroy()


def run(urls: abc.Sequence[str]) -> None:
    bases = [url if url.endswith("/") else f"{url}/" for url in urls]
    windows: list[webview.Window] = []
    shown, closing = [0], [False]
    show = functools.partial(_show, windows, shown)
    api = _GroveApi(lambda: show((shown[0] + 1) % len(windows)))
    for at, base in enumerate(bases):
        window = webview.create_window(
            f"lemon grove at {urllib.parse.urlsplit(base).hostname}",
            f"{base}grove",
            width=1200,
            height=800,
            hidden=at > 0,
            js_api=api,
        )
        assert window is not None
        window.events.closed += functools.partial(_close_all, windows, closing)
        windows.append(window)

    groves = [
        menu.MenuAction(f"Show {urllib.parse.urlsplit(base).netloc}", functools.partial(show, at))
        for at, base in enumerate(bases)
    ]
    webview.start(
        private_mode=False,  # keeps the pages' storage: saved views, kept conversations, cookies
        menu=[menu.Menu("Groves", groves)] if len(bases) > 1 else [],
    )
