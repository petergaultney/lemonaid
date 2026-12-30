"""The grove window's process: the window, hidden between uses and shown when its socket asks
(where it goes is `position`'s), and the grove it reloads every few seconds.

AppKit calls go to the main thread through `AppHelper.callAfter`. `window.run_js` waits for the
page on the main thread, so it is only ever called from another thread.
"""

import contextlib
import socketserver
import threading
import time
from collections import abc

import webview
from PyObjCTools import AppHelper

from .... import grove_name
from ....config import Config
from ....front_end.tmux import adapter
from ....log import get_logger
from .. import api, control, home
from . import far_page, native, position

_log = get_logger("grove.window")
REFRESH_SECONDS = 3.0


def _refresh(window: webview.Window, shared: api.Shared) -> None:
    try:
        shared.grove = shared.reload()
        shared.named = grove_name.current()
    except Exception:  # a refresh thread's top: log it and keep the last grove
        _log.exception("can't load the grove")
        return

    # Another grove's pages, which the switcher showed here, ask their own server (shim.js).
    window.run_js('window.groveData && !("groveNative" in window) && window.groveData()')


def _refresher(window: webview.Window, shared: api.Shared) -> None:
    while True:
        _refresh(window, shared)
        time.sleep(REFRESH_SECONDS)


def _show(window: webview.Window, shared: api.Shared, client: str) -> None:
    adapter.follow_pane_over(client)
    position.show(window, shared, client)


def _serve(window: webview.Window, shared: api.Shared, page: abc.Callable[[str], None]) -> None:
    path = control.socket_path()
    with contextlib.suppress(FileNotFoundError):
        path.unlink()

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            control.dispatch(
                self.rfile.readline().decode(),
                show=lambda client: _show(window, shared, client),
                hide=lambda: position.hide(window, shared),
                page=page,
            )

    with socketserver.ThreadingUnixStreamServer(str(path), Handler) as server:
        server.serve_forever()


def run(config: Config) -> None:
    shared, window_ref, pages = api.Shared(config), [], far_page.Pages()
    page_api = api.Api(
        shared,
        hide=lambda: position.hide(window_ref[0], shared),
        refresh=lambda: threading.Thread(
            target=_refresh, args=(window_ref[0], shared), daemon=True
        ).start(),
        leave=lambda: position.leave(window_ref[0], shared),
        stick=lambda: position.stick(window_ref[0], shared),
        drag=lambda: position.drag(window_ref[0]),
        home=lambda: threading.Timer(
            home.ANSWERED_SECONDS, window_ref[0].load_html, [home.load()]
        ).start(),
        link=pages.open,
    )
    window = webview.create_window(
        "lemon grove",
        html=home.load(),
        js_api=page_api,
        frameless=True,
        easy_drag=False,
        width=1200,
        height=800,
        hidden=True,
        transparent=True,
        text_select=True,  # pywebview's default injects user-select:none into every page it loads
    )
    window_ref.append(window)

    def started() -> None:
        AppHelper.callAfter(native.accessory)
        AppHelper.callAfter(native.follow_spaces, window.native)
        AppHelper.callAfter(native.on_moved, window.native, lambda: position.moved(window, shared))
        AppHelper.callAfter(
            native.on_displays_changed, lambda: position.displays_changed(window, shared)
        )
        threading.Thread(target=_serve, args=(window, shared, pages.open), daemon=True).start()
        _log.info("listening on %s", control.socket_path())

    # The first load runs while WebKit starts; it hands the page the grove once the page is loaded.
    threading.Thread(target=_refresher, args=(window, shared), daemon=True).start()
    # Private mode, pywebview's default, wipes the WebKit store every unbundled Python app shares, at
    # each start; the page keeps nothing there (window/settings.py keeps its state).
    webview.start(started, private_mode=False)
