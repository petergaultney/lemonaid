"""`lemonaid grove window remote`: other machines' web groves (`stand serve`), each in a window of
its own, one shown at a time.

Each window shows its server's own pages, as a browser does, so they are always the server's
version: a lemon's page opens in the same window, and its `grove` link comes back. A link in a page
is opened on this machine: a web link in the browser, an `obsidian://` link in Obsidian. Switching
groves (the prefix and then `g`, the Groves menu, or the picker the logo opens) shows another
grove's window in the place of the one shown, which is hidden rather than closed, so its page, its
open stream and its cookie stay as they were. A window the picker took to a grove it wasn't opened
on goes back to its own when its grove is chosen.

The windows have no title bar, as the local window has none. Dragging a page's header moves the
window, and double-clicking it fills the screen, through calls a browser showing the same page lacks.
"""

import functools
import threading
import urllib.parse
from collections import abc

import webview
from PyObjCTools import AppHelper
from webview import menu

from .. import home, links, settings
from . import native, zooming


class _GroveApi(links.LinkApi):
    def __init__(
        self,
        bases: abc.Sequence[str],
        next_grove: abc.Callable[[], bool],
        show_grove: abc.Callable[[int], None],
        drag: abc.Callable[[], None],
        double_clicked_bar: abc.Callable[[], None],
    ) -> None:
        self._bases, self._next_grove, self._show_grove = bases, next_grove, show_grove
        self._drag, self._double_clicked_bar = drag, double_clicked_bar

    def drag(self) -> None:
        self._drag()

    def double_clicked_bar(self) -> None:
        self._double_clicked_bar()

    def next_grove(self) -> bool:
        """Whether there was another grove to show."""
        return self._next_grove()

    def zoom(self, grove: str) -> dict:
        return settings.zoom(grove)

    def keep_zoom(self, grove: str, kept: dict) -> None:
        settings.keep_zoom(grove, kept)

    def letters(self) -> dict:
        return settings.letters()

    def keep_letters(self, kept: dict) -> None:
        settings.update({"letters": kept})

    def groves(self) -> list[dict]:
        return [{"name": urllib.parse.urlsplit(base).netloc, "url": base} for base in self._bases]

    def show_grove(self, url: str) -> bool:
        """Whether *url* is a grove with a window here, which is shown."""
        if url not in self._bases:
            return False

        self._show_grove(self._bases.index(url))
        return True


# Without data yet, the block kept for a reload must go too, or the first data would reopen on it.
_WHOLE = """
try { sessionStorage.removeItem("lemonaid-grove-zoomed"); } catch {}
if (typeof wholeGrove === "function" && DATA) { wholeGrove(); draw(); }
"""


def _show(windows: abc.Sequence[webview.Window], shown: list[int], at: int) -> bool:
    """*shown* holds the index of the window shown now."""
    if len(windows) < 2 or at == shown[0]:
        return False

    now, then = windows[shown[0]], windows[at]
    then.move(now.x, now.y)
    then.resize(now.width, now.height)
    then.show()
    then.evaluate_js(_WHOLE)
    now.hide()
    shown[0] = at
    return True


def _show_home(
    windows: abc.Sequence[webview.Window], bases: abc.Sequence[str], shown: list[int], at: int
) -> None:
    """Show the window at *at* on its own grove, which the picker may have taken it away from. The
    page that asked may be that window's, which has to get its answer before it is replaced."""
    if not (windows[at].get_current_url() or "").startswith(bases[at]):
        threading.Timer(home.ANSWERED_SECONDS, windows[at].load_url, [f"{bases[at]}grove"]).start()
    _show(windows, shown, at)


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
    api = _GroveApi(
        bases,
        lambda: show((shown[0] + 1) % len(windows)),
        functools.partial(_show_home, windows, bases, shown),
        lambda: AppHelper.callAfter(native.drag, windows[shown[0]].native),
        lambda: AppHelper.callAfter(
            zooming.double_clicked, windows[shown[0]].native, zooming.title_bar_action()
        ),
    )
    for at, base in enumerate(bases):
        window = webview.create_window(
            f"lemon grove at {urllib.parse.urlsplit(base).hostname}",
            f"{base}grove",
            width=1200,
            height=800,
            hidden=at > 0,
            js_api=api,
            frameless=True,
            easy_drag=False,  # dragging anywhere would take over text selection
            text_select=True,  # pywebview's default injects user-select:none into every page
        )
        assert window is not None
        window.events.closed += functools.partial(_close_all, windows, closing)
        windows.append(window)

    groves = [
        menu.MenuAction(f"Show {urllib.parse.urlsplit(base).netloc}", functools.partial(show, at))
        for at, base in enumerate(bases)
    ]
    kept: list = []  # the key's monitor, which stops when collected
    webview.start(
        lambda: AppHelper.callAfter(lambda: kept.append(zooming.zoom_on_key())),
        private_mode=False,  # keeps the pages' storage: saved views, kept conversations, cookies
        menu=[menu.Menu("Groves", groves)] if len(bases) > 1 else [],
    )
