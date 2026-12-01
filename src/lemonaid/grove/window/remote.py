"""`lemonaid grove window remote`: another machine's web grove (`stand serve`) in a window of its
own.

The window shows the server's own pages, as a browser does, so they are always the server's
version: a lemon's page opens in the same window, and its `grove` link comes back. A link in a page
is opened on this machine: a web link in the browser, an `obsidian://` link in Obsidian.
"""

import urllib.parse

import webview

from . import links


def run(url: str) -> None:
    base = url if url.endswith("/") else f"{url}/"
    webview.create_window(
        f"lemon grove at {urllib.parse.urlsplit(base).hostname}",
        f"{base}grove",
        width=1200,
        height=800,
        js_api=links.LinkApi(),
    )
    webview.start(private_mode=False)  # keeps the pages' storage: saved views, kept conversations
