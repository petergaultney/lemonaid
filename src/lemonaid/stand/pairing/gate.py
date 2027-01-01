"""What `stand serve` asks of a request before it answers: that it came from the home network to
one of the server's own names, and, when pairing is on, from a paired browser.

The `Host` check stops DNS rebinding: a page on another site whose name re-resolves to this
address sends its own name as `Host`. The device cookie is `SameSite=Strict`, so such a page
wouldn't carry it either.
"""

import dataclasses
import http.cookies
import ipaddress
import urllib.parse

COOKIE = "grove_device"
# What an unpaired browser may ask for. Chrome fetches the manifest and its icons without cookies,
# so a phone can install the grove only if they are open; they reveal its name and color.
OPEN_PATHS = frozenset(
    {
        "pair",
        "api/pair",
        "manifest.webmanifest",
        "icon.svg",
        "icon-192.png",
        "icon-512.png",
        "icon-maskable.png",
        "apple-touch-icon.png",
    }
)
# All a view-only device may ask for besides: what another machine needs to list this grove's lemons.
VIEW_PATHS = frozenset({"api/data", "api/changes"})
VIEW_ONLY_SAID = (
    b"This device is paired to list this grove's lemons only. To open them from it, pair it again"
    b" with a code from `lemonaid stand pair` without --view-only."
)


@dataclasses.dataclass(frozen=True)
class Gate:
    hosts: frozenset[str] = frozenset()  # names answered in `Host`, at any port; none means any
    network: ipaddress.IPv4Network | None = None  # the peers answered; None means any
    pairing: bool = False  # whether a browser must be paired
    secure: bool = False  # whether the server speaks HTTPS, so the cookie may say `Secure`


OPEN = Gate()


def _name(host: str) -> str:
    """The name in a `Host` header, without its port."""
    try:
        return urllib.parse.urlsplit(f"//{host}").hostname or ""
    except ValueError:
        return ""


def outside(gate: Gate, peer: str) -> bool:
    """Whether *peer* is an address *gate* doesn't answer, which the listener checks before TLS."""
    if gate.network is None:
        return False

    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return True

    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address not in gate.network


def refusal(gate: Gate, host: str, peer: str) -> str:
    """Why a request to *host* from *peer* isn't answered at all, or ""."""
    if gate.hosts and _name(host) not in gate.hosts:
        return "not a name this grove is served at"

    if outside(gate, peer):
        return "not from the local network"

    return ""


def cookie(header: str, name: str = COOKIE) -> str:
    jar = http.cookies.SimpleCookie()
    try:
        jar.load(header)
    except http.cookies.CookieError:
        return ""

    return jar[name].value if name in jar else ""


# A page another site's link opened comes without the `SameSite=Strict` cookie. Asking again from
# this page itself makes the request same-site, which carries it. A browser sends `Sec-Fetch-*` only
# over HTTPS or to localhost, so over plain HTTP a page request without the cookie can't tell a
# switch from an unpaired browser: it hops once, and a Strict marker cookie, which only that second
# ask carries, says it already has. A URL that differs only in its fragment would not be fetched
# again, so the fragment waits in `sessionStorage` for the page that loads next (`groves.js`).
HOP = (
    b'<!doctype html><meta charset="utf-8"><script>'
    b'try { if (location.hash) sessionStorage.setItem("lemonaid-hop-hash", location.hash); } catch {}'
    b'location.replace(location.href.split("#")[0]);</script>'
)
HOPPED = "grove_hopped"
_HOPPED_SECONDS = 60


def hops(fetch_site: str, fetch_mode: str, hopped: bool) -> bool:
    """Whether to answer a page request without the device cookie with `HOP`: a navigation from
    another site, or one that can't say where it came from, that hasn't hopped already."""
    if hopped:
        return False

    return not fetch_site or (fetch_site == "cross-site" and fetch_mode == "navigate")


def hopped_cookie(secure: bool, keep: bool) -> str:
    """The `Set-Cookie` value that marks a browser as having hopped, or with *keep* false, unmarks it."""
    flags = "; Secure" if secure else ""
    lasts = _HOPPED_SECONDS if keep else 0
    return f"{HOPPED}=1; Path=/; Max-Age={lasts}; HttpOnly; SameSite=Strict" + flags


def pairing_page(path: str, query: str) -> str:
    """Where a browser that asked for *path* unpaired goes to pair, told which lemon to go on to."""
    channel = urllib.parse.parse_qs(query).get("channel", [""])[0] if path == "lemon" else ""
    return "/pair" + (f"?{urllib.parse.urlencode({'channel': channel})}" if channel else "")


def set_cookie(value: str, secure: bool, lasts: float) -> str:
    """The `Set-Cookie` value that keeps *value* for *lasts* seconds from now."""
    flags = "; Secure" if secure else ""
    return f"{COOKIE}={value}; Path=/; Max-Age={int(lasts)}; HttpOnly; SameSite=Strict" + flags


_PLATFORMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Macintosh", "Mac"),
    ("Windows", "Windows"),
    ("CrOS", "ChromeOS"),
    ("Linux", "Linux"),
)
_BROWSERS = (
    ("Firefox/", "Firefox"),
    ("FxiOS/", "Firefox"),
    ("Edg", "Edge"),
    ("CriOS/", "Chrome"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)


def label(user_agent: str) -> str:
    """A device's name from its browser's user agent, such as "iPhone Safari"."""
    platform = next((name for mark, name in _PLATFORMS if mark in user_agent), "")
    browser = next((name for mark, name in _BROWSERS if mark in user_agent), "")
    return " ".join(filter(None, (platform, browser))) or "a browser"
