"""A lemon's pages over HTTP, under `/p/<token>/`, each in a sandbox with an opaque origin.

Every answer carries the CSP `sandbox` directive, so a page runs with no origin of its own
whether the lemon page frames it or it is opened alone: it can't call `/api/`, read the device
cookie or this site's storage, or register a service worker. A sandboxed page's own requests come
without the device cookie, so the pairing gate lets `/p/` through, and the token is what keeps
anyone else out. `_lemonaid/` at the top of each page is the stand's: its `page.js`, and the
page's store under `state/<key>`, which with the comments on the page (`comments/web.py`) is all
a page may write. Every HTML file gets the stand's comment script at its end.
"""

import json
import re
import typing as ty
import urllib.parse
from collections import abc
from importlib import resources

from . import state, store
from .comments import readers, web

PREFIX = "p/"
_OWN = {
    f"{store.RESERVED}/page.js": (__package__, "page.js"),
    web.SCRIPT: (web.__package__, "comments.js"),
    web.ANCHORS: (web.__package__, "penciled.js"),
    web.KEYS: (web.__package__, "pass_prefix.js"),
}
_STATE = f"{store.RESERVED}/state/"
_CORS = {"Access-Control-Allow-Origin": "null"}  # a sandboxed page's origin, for its store
_HOST = re.compile(r"[\w.-]+(?::\d+)?", re.ASCII)  # WebKit takes no IPv6 address in a policy


class Answer(ty.NamedTuple):
    status: int
    content: bytes
    kind: str
    headers: dict[str, str]


def policy(cdns: abc.Iterable[str], host: str, secure: bool) -> str:
    """The pages' Content-Security-Policy, allowing scripts and styles from *cdns* too.

    *host* is the request's `Host`, and *secure* whether the browser asked over HTTPS. WebKit
    matches a sandboxed page's `fetch` against its opaque origin, so `'self'` alone refuses the
    page its own store there, and so does a host without a scheme. An `http://` source would let
    an HTTPS page call the same host over HTTP."""
    hosts = " ".join(cdns)
    here = f"{'https' if secure else 'http'}://{host}" if _HOST.fullmatch(host) else ""
    return "; ".join(
        (
            "sandbox allow-scripts allow-downloads",
            "default-src 'self'",
            f"script-src 'self' 'unsafe-inline' {hosts}".strip(),
            f"style-src 'self' 'unsafe-inline' {hosts}".strip(),
            f"font-src 'self' data: {hosts}".strip(),
            "img-src 'self' data: blob:",
            f"connect-src 'self' {here}".strip(),
            "frame-ancestors 'self'",
            "form-action 'none'",
            "base-uri 'self'",
        )
    )


def _plain(status: int, text: str, cors: bool = True) -> Answer:
    headers = _CORS if cors else {}
    return Answer(status, text.encode(), "text/plain; charset=utf-8", headers)


def _found(path: str) -> tuple[store.Page | None, str]:
    """The page *path* (after `p/`) is in, and the rest of the path."""
    token, _, rest = path.partition("/")
    return state.by_token(token), urllib.parse.unquote(rest)


def _file(page: store.Page, inside: str, shown: bool, reader: readers.Reader) -> Answer:
    inside = inside if inside and not inside.endswith("/") else f"{inside}{store.INDEX}"
    if inside in _OWN:
        package, name = _OWN[inside]
        script = resources.files(package).joinpath(name).read_bytes()
        return Answer(200, script, store.TYPES[".js"], {"Access-Control-Allow-Origin": "*"})

    wanted = (page.path / inside).resolve()
    if not wanted.is_relative_to(page.path.resolve()) or not wanted.is_file():
        return _plain(404, "not found")

    kind = store.TYPES.get(wanted.suffix.lower())
    if kind is None:
        return _plain(404, "not found")

    content = wanted.read_bytes()
    if shown and wanted.suffix.lower() in web.COMMENTED:
        content += web.tag(page, wanted.relative_to(page.path.resolve()).as_posix(), reader)
    return Answer(200, content, kind, {"Access-Control-Allow-Origin": "*"})


def _answer(result: web.Result) -> Answer:
    if isinstance(result.content, str):
        return _plain(result.status, result.content)

    return Answer(result.status, json.dumps(result.content).encode(), "application/json", _CORS)


def get(path: str, query: str, shown: bool, reader: readers.Reader) -> Answer:
    """*shown* is whether the browser is opening the file to show it, not to read it from a
    script, and *reader* who it is."""
    page, inside = _found(path)
    if page is None:
        return _plain(404, "no such page")

    if inside == web.PATH:
        return _answer(web.get(page, query))

    if inside.startswith(_STATE):
        try:
            saved = state.load(page, inside.removeprefix(_STATE))
        except KeyError:
            return _plain(404, "nothing saved")
        return Answer(200, json.dumps(saved).encode(), "application/json", _CORS)

    return _file(page, inside, shown, reader)


def _writable(inside: str) -> bool:
    return inside.startswith(_STATE) or inside == web.PATH


def preflight(path: str, origin: str) -> Answer:
    """The browser's question before a page saves: yes only for its own store and comments."""
    page, inside = _found(path)
    if page is None or not _writable(inside) or origin != "null":
        return _plain(403, "only a page may save, to its own store", cors=False)

    return Answer(
        204,
        b"",
        "text/plain",
        {
            **_CORS,
            "Access-Control-Allow-Methods": "POST",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "600",
        },
    )


def post(
    path: str,
    query: str,
    origin: str,
    kind: str,
    sent: bytes,
    wake: abc.Callable[[str, str, str], None],
    known: abc.Callable[[str], bool],
    commented: abc.Callable[[str, str, str], None],
) -> Answer:
    """Save what a page sent to its store, and with `?notify=1`, tell its lemon (*wake*), or
    change its comments and tell its lemon of a new one (*commented*); *known* says whether a
    reader's device is still paired. Only a page saves: its origin is `null` and it sends JSON,
    so another site's form can't."""
    page, inside = _found(path)
    if page is None or not _writable(inside):
        return _plain(404, "not found")

    if origin != "null" or kind != "application/json":
        return _plain(403, "only a page may save, to its own store", cors=False)

    if inside == web.PATH:
        return _answer(web.post(page, sent, known, commented))

    key = inside.removeprefix(_STATE)
    if problem := state.save(page, key, sent):
        return _plain(400, problem)

    if urllib.parse.parse_qs(query).get("notify") == ["1"]:
        wake(page.owner, page.name, key)
    return Answer(200, b'{"saved": true}', "application/json", _CORS)
