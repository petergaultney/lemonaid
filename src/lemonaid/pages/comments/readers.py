"""Who is commenting on a page, as far as the stand can tell.

A page runs sandboxed and its requests carry no cookie, so the stand can't see who sends a
comment. It does see the cookie on the request for the page itself. A browser that has opened the
stand has a signed cookie with its name, or with none, which means it is the owner's; the page it
opens gets a pass signed for that page and name, and its comments carry the pass. A browser that
only has a page's link has no cookie, so its comments have no pass and whatever name is typed.
A cookie or pass from a paired browser names its device, and is worth nothing once that device is
no longer paired. On a stand only its owner reaches (`[stand] only_me`), every browser is the owner's.

A name says whose comment it is, and doesn't limit anyone: a browser that can open the stand can
already write to its lemons as the owner.
"""

import base64
import hashlib
import hmac
import json
import typing as ty
import unicodedata
from collections import abc

from .. import state, store

Standing = ty.Literal["owner", "named", "link"]

COOKIE = "lemonaid_reader"
UNNAMED = "Reader"
_COOKIE_SECONDS = 400 * 24 * 3600  # the longest a browser keeps one
_MAX_NAME = 40
ONLY_ME = "only_me"  # in place of a device, on a stand only its owner reaches


class Reader(ty.NamedTuple):
    name: str
    standing: Standing
    device: str = ""  # the paired device it is on, when the stand pairs browsers


LINK = Reader(UNNAMED, "link")


def clean(name: object) -> str:
    """*name* on one line, without control or formatting characters, and short."""
    if not isinstance(name, str):
        return ""

    printable = "".join(c if unicodedata.category(c)[0] not in "CZ" else " " for c in name)
    return " ".join(printable.split())[:_MAX_NAME].strip()


def _mac(purpose: str, text: str) -> str:
    return hmac.new(state.secret(), f"{purpose}\n{text}".encode(), hashlib.sha256).hexdigest()


def _signed(purpose: str, value: object) -> str:
    text = base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")
    return f"{text}.{_mac(purpose, text)}"


def _opened(purpose: str, signed: object) -> ty.Any:
    """What `_signed` was given for *purpose*, or None."""
    text, _, mac = signed.partition(".") if isinstance(signed, str) else ("", "", "")
    if not text or not hmac.compare_digest(_mac(purpose, text).encode(), mac.encode()):
        return None

    return json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))


def set_cookie(name: str, device: str, secure: bool) -> str:
    """The `Set-Cookie` value that makes a browser *name*'s, or with "", the owner's. `Lax`, so a
    page opened from a link elsewhere still knows its reader."""
    flags = "; Secure" if secure else ""
    value = _signed("cookie", [clean(name), device])
    return f"{COOKIE}={value}; Path=/; Max-Age={_COOKIE_SECONDS}; HttpOnly; SameSite=Lax{flags}"


def _cookie(cookie: str) -> tuple[str, str] | None:
    found = _opened("cookie", cookie)
    return (found[0], found[1]) if found else None


def cookie_name(cookie: str) -> str:
    """The name in a browser's cookie, or "" for the owner's or none."""
    return (_cookie(cookie) or ("", ""))[0]


def by_cookie(
    cookie: str, owner_name: str, known: abc.Callable[[str], bool], only_me: bool
) -> Reader:
    """Who opens a page with *cookie*. *known* says whether a device is still paired, and *only_me*
    whether only the owner could be asking, whatever the cookie says."""
    found = _cookie(cookie)
    if only_me:
        return Reader((found and found[0]) or owner_name or UNNAMED, "owner", ONLY_ME)

    if not found or not known(found[1]):
        return LINK

    name, device = found
    if name and name != owner_name:
        return Reader(name, "named", device)

    return Reader(owner_name or UNNAMED, "owner", device)


def _purpose(page: store.Page) -> str:
    return f"pass {page.owner}/{page.name}"


def pass_for(page: store.Page, reader: Reader) -> str:
    return "" if reader.standing == "link" else _signed(_purpose(page), list(reader))


def by_pass(
    page: store.Page, sent: object, typed: object, known: abc.Callable[[str], bool]
) -> Reader | None:
    """Who sent a comment to *page* with the pass *sent*, or with none, under the name *typed*.
    None when the pass is no longer good."""
    if not sent:
        return Reader(clean(typed) or UNNAMED, "link")

    found = _opened(_purpose(page), sent)
    reader = Reader(*found) if found else None
    return reader if reader and known(reader.device) else None
