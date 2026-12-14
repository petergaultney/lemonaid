"""`lemonaid stand serve`: the grove window's page, served to a browser.

The page and its calls into Python are the grove window's (`window/api.py`). What a browser on
another machine can't use is left out: placing the window, and switching a terminal on the server.
Jumping to a lemon opens its own page instead (`lemon.py`), except in a desktop window on the
server itself, which switches the terminal as the local window does. Each page hears when the grove changed
over its own open stream (`changes.py`), where the window has Python push it.
"""

import dataclasses
import functools
import gzip
import hashlib
import http.server
import json
import select
import socket
import ssl
import threading
import time
import urllib.parse
from collections import abc

from .. import grove_name
from ..bookmark import marks
from ..brief import pr
from ..config import Config
from ..grove.window import api, data, edits
from ..harness import askers
from ..harness.openclaw import gateway
from ..inbox import db, pins
from ..log import get_logger
from ..pages import sandbox, wake
from ..pages.comments import readers
from ..pages.comments import web as comments
from . import (
    attachments,
    brief_page,
    changes,
    commands,
    connections,
    drafts,
    group_edit,
    lemon,
    listen,
    notes,
    pages,
    questions,
    stops,
)
from .pairing import codes, devices, gate
from .push import calls as push_calls
from .push import pusher

_log = get_logger("stand")

REFRESH_SECONDS = 3.0
_ZIP_ABOVE = 1024  # bytes; a smaller answer goes as it is
_LOOPBACK = frozenset({"127.0.0.1", "::1"})
_QUIET_SECONDS = 60.0
_MAX_CALL_BYTES = attachments.MAX_BYTES * 4 // 3 + 64 * 1024  # an attachment, as base64 in JSON


def _grove(named: grove_name.GroveName) -> pages.Grove:
    return pages.Grove(named.name or pages.Grove.name, named.color)


class _WebApi(api.Api):
    def __init__(
        self,
        shared: api.Shared,
        prs: pr.Lookup,
        served: dict[str, tuple[bytes, str]],
        **window: abc.Callable[[], None],
    ) -> None:
        """*prs* answers a PR's state without waiting; *served* is each page by its path, made
        again when the grove is renamed; *window* is the window `Api`'s callbacks."""
        super().__init__(shared, **window)
        self._prs = prs
        self._served = served

    def name_grove(self, name: str, color: str) -> str:
        problem = super().name_grove(name, color)
        if not problem:
            self._served.update(pages.served(self._shared.config.web, _grove(self._shared.named)))
        return problem

    def look(self) -> dict:
        return {
            **super().look(),
            "summoned": False,
            "summonPrefix": "",
        }  # a browser's page stays open, and has no tmux prefix

    def jump(self, channel: str) -> str | dict[str, str]:  # type: ignore[override]
        if marks.is_bookmark(channel):
            return (
                "A bookmark is a terminal on the computer; jump to it from the inbox or grove there"
            )

        with db.connect() as conn:
            found = db.get_by_channel(conn, channel, unread_only=False)
        return {"lemon": channel} if found else f"No live lemon on {channel}"

    def switch(self, channel: str) -> str:
        """The window's jump, which switches the server's terminal."""
        return super().jump(channel)

    def lemon(self, channel: str, width: int = brief_page.WIDTH) -> dict:
        grove = self._shared.grove
        group = lemon.group_of(grove.blocks, channel) if grove else ("", "")
        return lemon.view(channel, self._shared.config, self._prs, int(width), group)

    def talk(self, channel: str) -> dict:
        return lemon.talk(channel)

    def commands(self, channel: str) -> dict:
        return commands.of(channel)

    def say(self, channel: str, text: str, attached: abc.Sequence[str] = ()) -> str:
        return lemon.say(channel, text, self._shared.config, attached)

    def draft(self, channel: str) -> str:
        return drafts.of(channel)

    def clear_draft(self, channel: str) -> str:
        return drafts.clear(channel)

    def stop(self, channel: str) -> str:
        return stops.stop(channel)

    def answer(self, channel: str, asked: str, answers: abc.Sequence[dict]) -> str:
        return questions.answer(channel, askers.of(channel), asked, answers)

    def lemon_read(self, channel: str, read: bool) -> str:
        return lemon.set_read(channel, bool(read))

    def page_seen(self, token: str, latest: str) -> str:
        return lemon.page_seen(str(token), str(latest))

    def attach(self, name: str, mime: str, content: str) -> dict | str:
        return attachments.save(name, mime, content)

    def detach(self, found_id: str) -> str:
        return attachments.drop(found_id)

    def push_key(self) -> dict:
        return push_calls.key()

    def push_device(self, endpoint: str) -> bool:
        return push_calls.device(endpoint)

    def push_subscribe(self, subscription: dict) -> str:
        return push_calls.subscribe(subscription)

    def push_unsubscribe(self, endpoint: str) -> str:
        return push_calls.unsubscribe(endpoint)

    def push_test(self, endpoint: str) -> str:
        return push_calls.test(endpoint)

    def read(self, channel: str, news: float) -> None:
        """Mark the lemon read, as opening its page does, unless it has reported since *news*,
        the report the page last drew (`talk`'s `news`)."""
        with db.connect() as conn:
            db.mark_read_through(conn, channel, news)

    def vaults(self) -> list[str]:
        return [root.name for root in self._shared.config.brief.vaults]

    def pins(self) -> list[str]:
        """The pinned lemons' channels, in the inbox's order."""
        with db.connect() as conn:
            at = pins.pinned_positions(conn)
        return sorted(at, key=at.__getitem__)

    def _placed(self, channel: str) -> tuple[str, str] | str:
        grove = self._shared.grove
        if grove is None:
            return "the grove is loading"
        return edits.placed(grove, channel) or "the grove doesn't show that lemon"

    def lemon_edit_info(self, action: str, channel: str) -> dict:
        """The window's `edit_info` for a page that knows only the lemon."""
        at = self._placed(channel)
        return {"problem": at} if isinstance(at, str) else self.edit_info(action, *at, channel)

    def lemon_edit(self, action: str, channel: str, answer: str) -> dict:
        """What happened, and whether the lemon is gone from the inbox now, as an archived one is:
        the edits answer a refusal and a change alike in words, and its page has nothing to show."""
        at = self._placed(channel)
        said = at if isinstance(at, str) else self.edit(action, *at, channel, answer)
        with db.connect() as conn:
            row = db.get_by_channel(conn, channel, unread_only=False)
        return {"said": said, "gone": row is None or row.is_archived}

    def group_edit_info(self, name: str) -> dict:
        return group_edit.info(name)

    def group_edit(self, action: str, name: str, answer: str) -> str:
        return group_edit.make(action, name, answer)


# What a browser may call, named one by one so a method added to the native window isn't served
# by accident. The window's own placing (dismiss, drag, stick, to_terminal) and open_link are the
# browser's to do (shim.js) and aren't here.
_CALLS = frozenset(
    {
        "answer",
        "attach",
        "block_refusal",
        "clear_draft",
        "commands",
        "data",
        "detach",
        "draft",
        "edit",
        "edit_info",
        "group_edit",
        "group_edit_info",
        "jump",
        "lemon",
        "lemon_edit",
        "lemon_edit_info",
        "lemon_read",
        "log",
        "look",
        "name_grove",
        "named",
        "page_seen",
        "pins",
        "plant",
        "push_device",
        "push_key",
        "push_subscribe",
        "push_test",
        "push_unsubscribe",
        "read",
        "reframe",
        "refusal",
        "say",
        "search",
        "stop",
        "stump_drop",
        "stump_refusal",
        "switch",
        "talk",
        "usage",
        "usage_cached",
        "vaults",
    }
)


def _hung_up(connection: socket.socket) -> bool:
    """Whether the peer has closed *connection*, which a page sends nothing on after its request."""
    if not select.select([connection], [], [], 0)[0]:
        return False

    if not isinstance(connection, ssl.SSLSocket):
        try:
            return not connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True

    timeout = connection.gettimeout()
    connection.settimeout(
        0
    )  # readable may be only part of a TLS record, which a blocking read waits out
    try:
        return not connection.recv(1)  # TLS sockets refuse MSG_PEEK
    except ssl.SSLWantReadError:
        return False
    except OSError:
        return True
    finally:
        connection.settimeout(timeout)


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
    *page_cdns* is where a lemon's page may load scripts from, and *page_saved* hears what a page
    saved with `notify` (`sandbox`); *page_commented* hears of each comment on one, where
    *reader_name* is the owner's name and *only_me* makes everyone the owner."""

    class Handler(connections.Traced):
        protocol_version = "HTTP/1.1"  # a page's calls share one connection, not one each
        timeout = _QUIET_SECONDS  # a connection that sends nothing for this long is closed
        _set_cookie = ""  # what this request's answer gives the browser to keep
        _reader_cookie = ""  # and who it comments on pages as
        _device: devices.Device | None = None  # the paired device asking, when pairing is on

        def _common_headers(self) -> None:
            self.send_header("Referrer-Policy", "no-referrer")
            for cookie in filter(None, (self._set_cookie, self._reader_cookie)):
                self.send_header("Set-Cookie", cookie)

        def _send(
            self, status: int, content: bytes, kind: str, cache: str = "no-store", tag: str = ""
        ) -> None:
            zipped = len(content) > _ZIP_ABOVE and "gzip" in self.headers.get("Accept-Encoding", "")
            sent = gzip.compress(content, compresslevel=5) if zipped else content
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(sent)))
            self.send_header("Cache-Control", cache)
            self.send_header("Vary", "Accept-Encoding")
            if self.close_connection:
                self.send_header("Connection", "close")
            self._common_headers()
            if zipped:
                self.send_header("Content-Encoding", "gzip")
            if tag:
                self.send_header("ETag", tag)
            self.end_headers()
            self.wfile.write(sent)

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
            secure = let_in.secure or self.headers.get("X-Forwarded-Proto") == "https"
            policy = sandbox.policy(page_cdns, self.headers.get("Host", ""), secure)
            self.send_header("Content-Security-Policy", policy)
            self.send_header("X-Content-Type-Options", "nosniff")
            for name, value in answer.headers.items():
                self.send_header(name, value)
            self._common_headers()
            self.end_headers()
            self.wfile.write(answer.content)

        def _known(self, device: str) -> bool:
            """Whether *device*, or with "" an unpaired browser, may use the grove now."""
            if device == readers.ONLY_ME:
                return only_me

            if not let_in.pairing:
                return True

            return any(d.id == device for d in devices.listed(time.time()))

        def _reader(self) -> readers.Reader:
            cookie = gate.cookie(self.headers.get("Cookie", ""), readers.COOKIE)
            return readers.by_cookie(cookie, reader_name, self._known, only_me)

        def _comment_as(self, name: str) -> None:
            self._reader_cookie = readers.set_cookie(
                name, self._device.id if self._device else "", let_in.secure
            )

        def _redirect(self, to: str) -> None:
            self.send_response(302)
            self.send_header("Location", to)
            self.send_header("Content-Length", "0")
            self._common_headers()
            self.end_headers()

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
                    self._send(200, gate.HOP, "text/html; charset=utf-8")
                elif page:
                    self._set_cookie = (
                        gate.hopped_cookie(let_in.secure, keep=False) if hopped else ""
                    )
                    self._redirect("/pair")
                else:
                    self.close_connection = True  # a call's body is left unread
                    self._send(401, b"pair this browser with `lemonaid stand pair`", "text/plain")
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
            cookie = devices.pair(named, time.time(), spent.lasts)
            _log.info("paired %s from %s", named, self.client_address[0])
            self._set_cookie = gate.set_cookie(cookie, let_in.secure, spent.lasts)
            self._send(200, json.dumps({"paired": named}).encode(), "application/json")

        def do_GET(self) -> None:
            path = urllib.parse.urlsplit(self.path).path.strip("/").removesuffix("index.html")
            if not self._admitted(path):
                return

            if path.startswith(sandbox.PREFIX):
                asked = urllib.parse.urlsplit(self.path)
                # a browser says what it wants a file for only over HTTPS or to localhost
                shown = self.headers.get("Sec-Fetch-Dest", "iframe") in ("document", "iframe")
                where = path.removeprefix(sandbox.PREFIX)
                self._lemon_page(sandbox.get(where, asked.query, shown, self._reader()))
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

            found = served.get(path or "grove")
            if found and found[1].startswith("text/html") and path not in gate.OPEN_PATHS:
                kept = gate.cookie(self.headers.get("Cookie", ""), readers.COOKIE)
                self._comment_as(readers.cookie_name(kept))
            if found:
                self._page(*found)
            else:
                self._send(404, b"not found", "text/plain")

        def _client(self) -> str:
            """The browser's address, also behind a proxy on this machine, such as `tailscale
            serve`, which connects from here and names the browser in X-Forwarded-For. `tailscale
            serve` replaces the header; a proxy that appends to it adds the last entry, and the
            browser may have sent the ones before it."""
            peer = self.client_address[0]
            here = peer.startswith("127.") or peer in ("::1", self.server.server_address[0])
            forwarded = self.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
            return forwarded if here and forwarded else peer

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

        def _gone(self) -> bool:
            """Whether the page closed its end of a stream: it sends nothing after asking, so
            anything to read means it hung up."""
            return _hung_up(self.connection)

        def _from_the_page(self) -> bool:
            """A call from the served page: JSON, from the page's own origin. A page on another site
            can POST here as a form does, and the call's effect would happen though it can't read
            the answer. A client that sends no Origin is not a browser page."""
            origin = self.headers.get("Origin")
            same = not origin or urllib.parse.urlsplit(origin).netloc == self.headers.get("Host")
            return same and self.headers.get_content_type() == "application/json"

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
                origin, kind = self.headers.get("Origin", ""), self.headers.get_content_type()
                where = asked.path.strip("/").removeprefix(sandbox.PREFIX)
                self._lemon_page(
                    sandbox.post(
                        where,
                        asked.query,
                        origin,
                        kind,
                        sent,
                        page_saved,
                        self._known,
                        page_commented,
                    )
                )
                return

            name = self.path.removeprefix("/api/")
            if name == "pair" and let_in.pairing and self._from_the_page():
                self._pair(sent)
                return
            if name == "note" and self._from_the_page():
                self._note(sent)
                return
            if name == "comment_as" and self._from_the_page():
                self._reader_name(sent)
                return

            if not self.path.startswith("/api/") or name not in _CALLS:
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

        def _reader_name(self, sent: bytes) -> None:
            """Who this browser comments on pages as, after changing it if *sent* names someone."""
            try:
                named = json.loads(sent or b"[]")
            except ValueError:
                named = []
            kept = gate.cookie(self.headers.get("Cookie", ""), readers.COOKIE)
            name = readers.cookie_name(kept)
            if isinstance(named, list) and named:
                name = readers.clean(named[0])
                self._comment_as(name)
            result = {"name": name, "owner": reader_name}
            self._send(200, json.dumps(result).encode(), "application/json")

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
        shared.grove = shared.reload()
        named = grove_name.current()
        if named != shared.named:
            shared.named = named
            served.update(pages.served(shared.config.web, _grove(named)))
        seen.saw(data.shown(shared.grove) | {"named": dataclasses.asdict(named)})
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
    served = pages.served(config.web, _grove(shared.named))
    _reload(shared, seen, told_phones, served)
    nothing = lambda: None  # noqa: E731
    calls = _WebApi(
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
        page_cdns=config.web.page_cdns,
        page_saved=wake.waker(),
        page_commented=comments.teller(config.web.comment_instructions),
        reader_name=readers.clean(config.web.reader_name),
        only_me=config.web.only_me,
    )
    listen.run(places, port, handler_for, tls, told, every)
