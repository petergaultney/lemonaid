"""`lemonaid stand serve`: the grove window's page, served to a browser.

The page and its calls into Python are the grove window's (`window/api.py`). What a browser on
another machine can't use is left out: placing the window, and switching a terminal on the server.
Jumping to a lemon opens its own page instead (`lemon.py`), except in a desktop window on the
server itself, which switches the terminal as the local window does. Each page hears when the grove changed
over its own open stream (`changes.py`), where the window has Python push it.
"""

import functools
import hashlib
import http.server
import json
import ssl
import threading
import time
import urllib.parse
from collections import abc

from .. import grove_name, keys
from ..brief import pr
from ..config import Config
from ..grove.source import tree_ids
from ..grove.window import api, data
from ..harness.openclaw import gateway
from ..log import get_logger
from ..pages import sandbox, serving, wake
from ..pages.comments import readers
from ..pages.comments import web as comments
from ..remote_groves import opening
from . import (
    attachment_serving,
    attachments,
    browser_calls,
    changes,
    lemon,
    lemon_file_serving,
    listen,
    notes,
    pages,
    replies,
    sent_by_lemon,
)
from .pairing import codes, devices, gate
from .push import pusher

_log = get_logger("stand")

REFRESH_SECONDS = 3.0
_LOOPBACK = frozenset({"127.0.0.1", "::1"})
_MAX_CALL_BYTES = attachments.MAX_BYTES * 4 // 3 + 64 * 1024  # an attachment, as base64 in JSON


def _handler(
    calls: api.Api,
    served: abc.Mapping[str, tuple[bytes, str]],
    seen: changes.Changes,
    let_in: gate.Gate = gate.OPEN,
    page_cdns: abc.Collection[str] = (),
    page_saved: abc.Callable[[str, str, str], None] = lambda owner, name, key: None,
    page_commented: abc.Callable[[str, str, str], None] = lambda owner, name, comment: None,
    reader_name: str = "",
    only_me: bool = False,
) -> type[http.server.BaseHTTPRequestHandler]:
    """*served* is each page and icon by its path, with its content type (`pages.served`).
    The arguments from *page_cdns* on are a lemon's pages' (`serving.Rules`)."""
    rules = serving.Rules(let_in, page_cdns, page_saved, page_commented, reader_name, only_me)

    class Handler(replies.Replies):
        _device: devices.Device | None = None  # the paired device asking, when pairing is on

        def _owner(self) -> str:
            """The owner's configured name, when only the owner can reach the stand or this
            browser is one the owner paired; else "". A name the browser gave itself never counts."""
            trusted = rules.only_me or (rules.let_in.pairing and self._device is not None)
            return reader_name if trusted else ""

        def _page(self, content: bytes, kind: str) -> None:
            """A page the browser keeps, and fetches again only once it has changed."""
            tag = f'"{hashlib.blake2b(content, digest_size=8).hexdigest()}"'
            if let_in.pairing:
                self._send(200, content, kind)  # no copy kept on a device, beyond its own pages
                return

            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.send_header("ETag", tag)
                self._common_headers()
                self.end_headers()
                return

            self._send(200, content, kind, cache="no-cache", tag=tag)

        def _lemon_page(self, answer: sandbox.Answer) -> None:
            self.send_response(answer.status)
            self.send_header("Content-Type", answer.kind)
            self.send_header("Content-Length", str(len(answer.content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", serving.policy(rules, self.headers))
            self.send_header("X-Content-Type-Options", "nosniff")
            for name, value in answer.headers.items():
                self.send_header(name, value)
            self._common_headers()
            self.end_headers()
            self.wfile.write(answer.content)

        def _attachment(self, path: str) -> None:
            answer = (
                lemon_file_serving.get(path)
                if path.startswith(sent_by_lemon.PREFIX)
                else attachment_serving.get(path)
            )
            if answer is None:
                self._send(404, b"not found", "text/plain")
                return

            self.send_response(200)
            self.send_header("Content-Length", str(len(answer.content)))
            # a paired device keeps no copy, as with the pages
            kept = "no-store" if let_in.pairing else "private, max-age=86400"
            self.send_header("Cache-Control", kept)
            for name, value in answer.headers.items():
                self.send_header(name, value)
            self._common_headers()
            self.end_headers()
            self.wfile.write(answer.content)

        def _comment_as(self, name: str) -> None:
            self._reader_cookie = readers.set_cookie(
                name, self._device.id if self._device else "", let_in.secure
            )

        def _admitted(self, path: str) -> bool:
            """Whether to answer this request, having answered it with a refusal if not."""
            self._set_cookie, self._reader_cookie, self._device = "", "", None
            why = gate.refusal(let_in, self.headers.get("Host", ""), self.client_address[0])
            if why:
                self.close_connection = True
                self._send(403, why.encode(), "text/plain")
                return False

            if not let_in.pairing or path in gate.OPEN_PATHS or path.startswith(sandbox.PREFIX):
                return True  # a lemon's page comes without the cookie; its token admits it

            cookie = gate.cookie(self.headers.get("Cookie", ""))
            device, touched = devices.find(cookie, time.time()) if cookie else (None, False)
            if device is None:
                page = self.command == "GET" and not path.startswith("api/")
                site, mode = (self.headers.get(f"Sec-Fetch-{h}", "") for h in ("Site", "Mode"))
                hopped = bool(gate.cookie(self.headers.get("Cookie", ""), gate.HOPPED))
                if page and gate.hops(site, mode, hopped):
                    self._set_cookie = gate.hopped_cookie(let_in.secure, keep=True)
                    self._send(200, gate.HOP, "text/html; charset=utf-8", hop=True)
                elif page:
                    self._set_cookie = (
                        gate.hopped_cookie(let_in.secure, keep=False) if hopped else ""
                    )
                    self._redirect(gate.pairing_page(path, urllib.parse.urlsplit(self.path).query))
                else:
                    self.close_connection = True  # a call's body is left unread
                    self._send(401, b"pair this browser with `lemonaid stand pair`", "text/plain")
                return False

            if device.view_only and path not in gate.VIEW_PATHS:
                self.close_connection = True  # a call's body is left unread
                self._send(403, gate.VIEW_ONLY_SAID, "text/plain")
                return False

            if touched:
                self._set_cookie = gate.set_cookie(cookie, let_in.secure, device.lasts)
            self._device = device
            return True

        def _pair(self, sent: bytes) -> None:
            """A browser's pairing code, which earns it a device cookie if it is the pending one."""
            try:
                code = json.loads(sent or b"{}").get("code", "")
            except (ValueError, AttributeError):
                code = ""
            spent = codes.redeem(str(code), time.time()) if code else None
            if spent is None:
                _log.info("a wrong or expired pairing code from %s", self.client_address[0])
                self._send(403, b"that code is wrong or has expired", "text/plain")
                return

            named = spent.label or gate.label(self.headers.get("User-Agent", ""))
            cookie = devices.pair(named, time.time(), spent.lasts, spent.view_only)
            _log.info(
                "paired %s%s from %s",
                named,
                " (view only)" if spent.view_only else "",
                self.client_address[0],
            )
            self._set_cookie = gate.set_cookie(cookie, let_in.secure, spent.lasts)
            self._send(200, json.dumps({"paired": named}).encode(), "application/json")

        def do_GET(self) -> None:
            path = urllib.parse.urlsplit(self.path).path.strip("/").removesuffix("index.html")
            if not self._admitted(path):
                return

            if path.startswith(sandbox.PREFIX):
                asked = urllib.parse.urlsplit(self.path)
                self._lemon_page(serving.get(rules, path, asked.query, self.headers))
                return

            if path.startswith((attachment_serving.PREFIX, sent_by_lemon.PREFIX)):
                self._attachment(urllib.parse.urlsplit(self.path).path.lstrip("/"))
                return

            if path == "api/changes":
                self._stream(lambda write: changes.stream(seen, write, self._gone))
                return

            if path == "api/talk-changes":
                asked = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                mark = functools.partial(lemon.mark, asked.get("channel", [""])[0])
                self._stream(lambda write: changes.watch(mark, write, self._gone))
                return

            if not path and pages.for_phone(self.headers.get("User-Agent", "")):
                self._redirect("groups")
                return

            asked = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            channel = asked.get("channel", [""])[0]
            if path == "lemon" and opening.is_far(channel):
                self._redirect(f"elsewhere?{urllib.parse.urlencode({'channel': channel})}")
                return

            found = served.get(path or "grove")
            if found and found[1].startswith("text/html") and path not in gate.OPEN_PATHS:
                kept = gate.cookie(self.headers.get("Cookie", ""), readers.COOKIE)
                self._comment_as(readers.cookie_name(kept))
            if found:
                self._page(*found)
            else:
                self._send(404, b"not found", "text/plain")

        def _stream(self, run: abc.Callable[[abc.Callable[[bytes], None]], None]) -> None:
            """A stream of server-sent events that *run* writes, if this browser may open one."""
            with seen.admitted(self._client()) as ok:
                if not ok:
                    self._send(204, b"", "text/plain")  # EventSource stops on 204; the page polls
                    return

                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self._common_headers()
                self.end_headers()
                self.close_connection = True  # a stream ends only with its connection

                def write(event: bytes) -> None:
                    self.wfile.write(event)
                    self.wfile.flush()

                try:
                    run(write)
                except (BrokenPipeError, ConnectionResetError):
                    _log.debug("a page closed its stream of changes")

        def do_POST(self) -> None:
            self._set_cookie = ""
            length = int(self.headers.get("Content-Length") or 0)
            if length > _MAX_CALL_BYTES:
                self.close_connection = True  # what it sent is left unread
                self._send(413, b"too large", "text/plain")
                return

            if not self._admitted(urllib.parse.urlsplit(self.path).path.strip("/")):
                return  # unread, so the connection closes

            sent = self.rfile.read(length)

            asked = urllib.parse.urlsplit(self.path)
            if asked.path.strip("/").startswith(sandbox.PREFIX):
                where = asked.path.strip("/")
                self._lemon_page(serving.post(rules, where, asked.query, self.headers, sent))
                return

            name = self.path.removeprefix("/api/")
            if name == "pair" and let_in.pairing and self._from_the_page():
                self._pair(sent)
                return
            if name == "note" and self._from_the_page():
                self._note(sent)
                return
            if name == "comment_as" and self._from_the_page():
                name, changed = serving.reader_name(self.headers, sent)
                if changed:
                    self._comment_as(name)
                named = {"name": name, "owner": reader_name}
                self._send(200, json.dumps(named).encode(), "application/json")
                return

            if not self.path.startswith("/api/") or name not in browser_calls.CALLS:
                self._send(404, b"not found", "text/plain")
                return

            if not self._from_the_page():
                self._send(403, b"only the grove page may call this", "text/plain")
                return

            if name == "switch" and self._client() not in _LOOPBACK:
                self._send(
                    403, b"only a browser on this machine can switch its terminal", "text/plain"
                )
                return
            if name == "name_grove" and self._client() not in _LOOPBACK:
                self._send(403, b"only a browser on this machine can name the grove", "text/plain")
                return

            began = time.monotonic()
            try:
                args = json.loads(sent or b"[]")
                if name in browser_calls.AS_OWNER:
                    args = [self._owner(), *args]
                result = getattr(calls, name)(*args)
            except (ValueError, TypeError) as error:
                notes.call(name, time.monotonic() - began, str(error), self.client_address[0])
                self._send(400, str(error).encode(), "text/plain")
                return

            if self._device and name == "push_subscribe" and result == "on":
                devices.link_push(self._device.id, args[0]["endpoint"])
            if self._device and name == "push_device" and result:  # turned on before pairing
                devices.link_push(self._device.id, args[0])
            notes.call(name, time.monotonic() - began, "", self.client_address[0])
            self._send(200, json.dumps(result).encode(), "application/json")

        def do_OPTIONS(self) -> None:
            """A browser's preflight, which only a lemon page's store answers yes to."""
            path = urllib.parse.urlsplit(self.path).path.strip("/")
            if not self._admitted(path):
                return

            if not path.startswith(sandbox.PREFIX):
                self._send(405, b"not allowed", "text/plain")
                return

            where = path.removeprefix(sandbox.PREFIX)
            self._lemon_page(sandbox.preflight(where, self.headers.get("Origin", "")))

        def _note(self, sent: bytes) -> None:
            try:
                found = json.loads(sent or b"[]") if len(sent) <= 64_000 else []
            except ValueError:
                found = []
            for event in found if isinstance(found, list) else [found]:
                if isinstance(event, dict):
                    notes.write({"kind": "page", **event}, self.client_address[0])
            self._send(204, b"", "text/plain")

        def log_message(self, format: str, *args: object) -> None:
            _log.debug(format, *args)

    return Handler


def _reload(
    shared: api.Shared,
    seen: changes.Changes,
    told: pusher.Pusher,
    served: dict[str, tuple[bytes, str]],
) -> None:
    """Loads the grove, and makes the pages again once the grove's name or color changed."""
    try:
        shared.grove = tree_ids.identified(shared.reload())
        named = grove_name.current()
        if named != shared.named:
            shared.named = named
            served.update(
                pages.served(
                    shared.config.stand,
                    pages.grove_of(named),
                    keys.of_threads(shared.config.tui.keybindings),
                )
            )
        seen.saw(data.shown(shared.grove) | grove_name.said(named))
        told.saw(shared.grove)
    except Exception:  # a refresh thread's top: log it and keep the last grove
        _log.exception("can't load the grove")


def _refresher(
    shared: api.Shared,
    seen: changes.Changes,
    told: pusher.Pusher,
    served: dict[str, tuple[bytes, str]],
) -> None:
    while True:
        time.sleep(REFRESH_SECONDS)
        _reload(shared, seen, told, served)


def serve(
    config: Config,
    places: abc.Callable[[], listen.Place | None],
    port: int,
    tls: ssl.SSLContext | None,
    told: abc.Callable[[listen.Place | None], None],
    every: float,
    pushable: abc.Callable[[], abc.Container[str]] | None,
) -> None:
    """Serve the grove wherever *places* says, for as long as it runs (`listen.run`). *pushable*
    names the push endpoints notifications may go to now, when not every subscribed one may."""
    gateway.hold()
    shared, seen = api.Shared(config), changes.Changes()
    told_phones = pusher.Pusher(pushable)
    served = pages.served(
        config.stand, pages.grove_of(shared.named), keys.of_threads(config.tui.keybindings)
    )
    _reload(shared, seen, told_phones, served)
    nothing = lambda: None  # noqa: E731
    calls = browser_calls.WebApi(
        shared,
        pr.Cache(pr.configured(config.brief.pr_state)).get,
        served,
        hide=nothing,
        refresh=lambda: threading.Thread(
            target=_reload, args=(shared, seen, told_phones, served), daemon=True
        ).start(),
        leave=nothing,
        stick=nothing,
        drag=nothing,
        home=nothing,
    )
    threading.Thread(
        target=functools.partial(_refresher, shared, seen, told_phones, served), daemon=True
    ).start()
    handler_for = functools.partial(
        _handler,
        calls,
        served,
        seen,
        page_cdns=config.stand.page_cdns,
        page_saved=wake.waker(),
        page_commented=comments.teller(config.stand.comment_instructions),
        reader_name=readers.clean(config.stand.reader_name),
        only_me=config.stand.only_me,
    )
    listen.run(places, port, handler_for, tls, told, every)
