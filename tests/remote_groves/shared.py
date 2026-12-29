"""A stand serving a small grove, for a client on the same machine to connect to."""

import contextlib
import http.server
import ssl
import threading
import types
from collections import abc

from lemonaid import grove_name
from lemonaid.config import load_config
from lemonaid.grove.layout import state
from lemonaid.grove.source import blocks, live
from lemonaid.grove.tui.frame import Grove
from lemonaid.grove.window import data
from lemonaid.stand import changes, server
from lemonaid.stand.pairing import gate
from tests.grove.shared import block, lemon, tree


def garden(*more) -> tuple:
    """Block 1 `herbs` with a tree of two lemons, and block 2 `roots` with a tree of one."""
    return (
        block(
            "herbs",
            "1",
            tree("mint", lemon("claude:m1", "MintLeaf"), lemon("codex:m2", "SageWise", "blocked")),
            *more,
        ),
        block("roots", "2", tree("beet", lemon("claude:b1", "BeetRoot"))),
    )


def grove(monkeypatch, found: tuple | None = None) -> Grove:
    """*found* laid out as a grove, leaving this grove's own layout as it was."""
    own = state.load()
    with monkeypatch.context() as patch:
        patch.setattr(blocks, "blocks", lambda *_args, **_kw: garden() if found is None else found)
        shown = live.fresh(load_config(), None)
    state.save(own)
    return shown


class Calls:
    """The one call a connected machine makes."""

    def __init__(self, shown: Grove, name: str = "Orchard") -> None:
        self.grove = shown
        self.named = grove_name.GroveName(name)

    def data(self) -> dict:
        return data.shown(self.grove) | grove_name.said(self.named)


@contextlib.contextmanager
def stand(
    calls: Calls,
    seen: changes.Changes,
    let_in: gate.Gate = gate.OPEN,
    tls: ssl.SSLContext | None = None,
    pages: abc.Mapping[str, tuple[bytes, str]] = types.MappingProxyType({}),
) -> abc.Iterator[str]:
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), server._handler(calls, dict(pages), seen, let_in)
    )
    httpd.daemon_threads = True
    if tls:
        httpd.socket = tls.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"{'https' if tls else 'http'}://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()
