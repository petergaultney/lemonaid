"""Windows for pages on connected groves' stands, each opened as that connection: trusting the
authority it trusts and paired as it is, where a browser would need both set up again."""

import dataclasses
import html
import threading
from collections import abc
from typing import Any

import Foundation
import objc
import WebKit
import webview
from PyObjCTools import AppHelper
from webview.platforms import cocoa

from ...log import get_logger
from ...remote_groves import connections, snapshots
from ...remote_groves.connections import Connection
from ...stand.pairing import gate
from . import far_trust, links, native

_log = get_logger("grove.window")
_SUPERSEDED = {-999, 102}  # a load given up for another, or refused by the delegate itself


def of(url: str, among: abc.Iterable[Connection]) -> Connection | None:
    """The connection *url* is a page of, if any."""
    try:
        at = far_trust.address(url)
    except ValueError:
        return None

    return next((c for c in among if far_trust.address(c.url) == at), None)


def stays(url: str, main_frame: bool, connection: Connection) -> bool:
    """Whether a page of *connection* may go to *url* in its window. Cookies ignore ports, so no
    other server on its host may be asked there, in a frame either."""
    if url.startswith("about:"):
        return True

    try:
        at, home = far_trust.address(url), far_trust.address(connection.url)
    except ValueError:
        return False

    return at == home or (not main_frame and at[1] != home[1])


class _Delegate(cocoa.BrowserView.BrowserDelegate):
    connection = objc.ivar()
    refused = objc.ivar.bool()

    def webView_didReceiveAuthenticationChallenge_completionHandler_(
        self, webview, challenge, handler
    ):
        answer = far_trust.judge(challenge, self.connection)
        self.refused = answer == far_trust.REFUSED
        handler(*answer)

    def webView_decidePolicyForNavigationAction_decisionHandler_(self, webview, action, handler):
        url, frame = str(action.request().URL().absoluteString()), action.targetFrame()
        if frame is None or stays(url, frame.isMainFrame(), self.connection):
            objc.super(_Delegate, self).webView_decidePolicyForNavigationAction_decisionHandler_(
                webview, action, handler
            )
            return

        handler(WebKit.WKNavigationActionPolicyCancel)
        if frame.isMainFrame():
            links.open_link(url)

    def webView_didFailProvisionalNavigation_withError_(self, webview, _navigation, error):
        if error.code() in _SUPERSEDED and not self.refused:
            return

        why = "its certificate can't be trusted" if self.refused else error.localizedDescription()
        self.refused = False
        _log.warning("no page from %s: %s", snapshots.name(self.connection), why)
        said = html.escape(f"{snapshots.name(self.connection)} can't be shown: {why}")
        webview.loadHTMLString_baseURL_(
            f"<p style='font: 16px system-ui; margin: 3em'>{said}", None
        )


_ViewHost = cocoa.BrowserView.WebKitHost


class _FreshHost(_ViewHost):
    """A web view with storage of its own, kept in memory: the store pywebview gives every window
    is on disk and shared with `grove window remote`, whose pairing with the same stand the cookie
    would replace. WebKit takes a view's store only as it is made, so this stands in for
    pywebview's class for the one view made next."""

    def initWithFrame_configuration_(self, frame, config):
        cocoa.BrowserView.WebKitHost = _ViewHost
        config.setWebsiteDataStore_(WebKit.WKWebsiteDataStore.nonPersistentDataStore())
        return objc.super(_FreshHost, self).initWithFrame_configuration_(frame, config)


def _cookie(connection: Connection) -> Any:
    """Its pairing, as its stand gives a browser one."""
    scheme, host, _ = far_trust.address(connection.url)
    secure = {Foundation.NSHTTPCookieSecure: "TRUE"} if scheme == "https" else {}
    return Foundation.NSHTTPCookie.cookieWithProperties_(
        {
            Foundation.NSHTTPCookieName: gate.COOKIE,
            Foundation.NSHTTPCookieValue: connection.cookie,
            Foundation.NSHTTPCookieDomain: host,
            Foundation.NSHTTPCookiePath: "/",
            Foundation.NSHTTPCookieSameSitePolicy: Foundation.NSHTTPCookieSameSiteStrict,
            "HttpOnly": "TRUE",
        }
        | secure
    )


@dataclasses.dataclass(frozen=True)
class _Shown:
    window: webview.Window
    delegate: _Delegate  # WebKit doesn't keep it


def _load(shown: _Shown, connection: Connection, url: str) -> None:
    shown.delegate.connection = connection
    view = cocoa.BrowserView.instances[shown.window.uid].webview
    view.setNavigationDelegate_(shown.delegate)
    request = Foundation.NSURLRequest.requestWithURL_(Foundation.NSURL.URLWithString_(url))

    def load() -> None:
        view.loadRequest_(request)

    if connection.cookie:
        store = view.configuration().websiteDataStore().httpCookieStore()
        store.setCookie_completionHandler_(_cookie(connection), load)
    else:
        load()
    native.follow_spaces(shown.window.native)
    native.raise_(shown.window.native)


class Pages:
    """A window for each connection, shown again for each of its pages until it is closed."""

    def __init__(self) -> None:
        self._shown: dict[str, _Shown] = {}
        self._opening = threading.Lock()

    def _window(self, connection: Connection) -> _Shown | None:
        if shown := self._shown.get(connection.id):
            return shown

        cocoa.BrowserView.WebKitHost = _FreshHost
        window = webview.create_window(
            f"lemon on {snapshots.name(connection)}",
            html="",
            js_api=links.LinkApi(),
            width=1000,
            height=800,
            text_select=True,
        )
        if window is None or not window.events.shown.wait(10):
            return None

        window.events.closed += lambda: self._shown.pop(connection.id, None)
        self._shown[connection.id] = _Shown(window, _Delegate.alloc().init())
        return self._shown[connection.id]

    def open(self, url: str) -> None:
        """Show *url* here if it is a connected grove's, else hand it to the system. Called off the
        main thread, which makes the window."""
        connection = of(url, connections.listed())
        if connection is None:
            links.open_link(url)
            return

        with self._opening:
            shown = self._window(connection)
        if shown is None:
            _log.warning("no window opened for %s", url)
            return

        AppHelper.callAfter(_load, shown, connection, url)
