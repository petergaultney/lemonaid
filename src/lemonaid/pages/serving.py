"""What the stand answers when a browser asks for a lemon's page (`sandbox.py`), and who is asking."""

import email.message
import functools
import json
import time
import typing as ty
from collections import abc

from ..stand.pairing import devices, gate
from . import sandbox
from .comments import readers


class Rules(ty.NamedTuple):
    """*cdns* is where a page may load scripts from, *saved* hears what a page saved with `notify`,
    and *commented* hears of each comment on one, where *reader_name* is the owner's name and
    *only_me* makes everyone the owner."""

    let_in: gate.Gate
    cdns: abc.Collection[str]
    saved: abc.Callable[[str, str, str], None]
    commented: abc.Callable[[str, str, str], None]
    reader_name: str
    only_me: bool


def policy(rules: Rules, headers: email.message.Message) -> str:
    secure = rules.let_in.secure or headers.get("X-Forwarded-Proto") == "https"
    return sandbox.policy(rules.cdns, headers.get("Host", ""), secure)


def _known(rules: Rules, device: str) -> bool:
    """Whether *device*, or with "" an unpaired browser, may use the grove now."""
    if device == readers.ONLY_ME:
        return rules.only_me

    if not rules.let_in.pairing:
        return True

    return any(d.id == device for d in devices.listed(time.time()))


def get(rules: Rules, path: str, query: str, headers: email.message.Message) -> sandbox.Answer:
    known = functools.partial(_known, rules)
    cookie = gate.cookie(headers.get("Cookie", ""), readers.COOKIE)
    reader = readers.by_cookie(cookie, rules.reader_name, known, rules.only_me)
    shown = headers.get("Sec-Fetch-Dest", "iframe") in ("document", "iframe")
    # a browser says what it wants a file for only over HTTPS or to localhost
    return sandbox.get(path.removeprefix(sandbox.PREFIX), query, shown, reader)


def post(
    rules: Rules, path: str, query: str, headers: email.message.Message, sent: bytes
) -> sandbox.Answer:
    return sandbox.post(
        path.removeprefix(sandbox.PREFIX),
        query,
        headers.get("Origin", ""),
        headers.get_content_type(),
        sent,
        rules.saved,
        functools.partial(_known, rules),
        rules.commented,
    )


def reader_name(headers: email.message.Message, sent: bytes) -> tuple[str, bool]:
    """Who this browser comments on pages as, and whether *sent* changed it by naming someone."""
    try:
        named = json.loads(sent or b"[]")
    except ValueError:
        named = []
    if isinstance(named, list) and named:
        return readers.clean(named[0]), True

    return readers.cookie_name(gate.cookie(headers.get("Cookie", ""), readers.COOKIE)), False
