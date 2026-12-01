"""What `grove serve` asks of a request before it answers: that it came from the home network to
one of the server's own names, and, when pairing is on, from a paired browser.

The `Host` check stops DNS rebinding: a page on another site whose name re-resolves to this
address sends its own name as `Host`. The device cookie is `SameSite=Strict`, so such a page
wouldn't carry it either.
"""

import dataclasses
import http.cookies
import ipaddress

COOKIE = "grove_device"
OPEN_PATHS = frozenset({"pair", "api/pair"})  # what an unpaired browser may ask for


@dataclasses.dataclass(frozen=True)
class Gate:
    hosts: frozenset[str] = frozenset()  # `Host` values answered, lowercase; none means any
    network: ipaddress.IPv4Network | None = None  # the peers answered; None means any
    pairing: bool = False  # whether a browser must be paired
    secure: bool = False  # whether the server speaks HTTPS, so the cookie may say `Secure`


OPEN = Gate()


def refusal(gate: Gate, host: str, peer: str) -> str:
    """Why a request to *host* from *peer* isn't answered at all, or ""."""
    if gate.hosts and host.lower() not in gate.hosts:
        return "not a name this grove is served at"

    if gate.network is not None:
        try:
            address = ipaddress.ip_address(peer)
        except ValueError:
            return "not from the local network"

        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if address not in gate.network:
            return "not from the local network"

    return ""


def cookie(header: str) -> str:
    jar = http.cookies.SimpleCookie()
    try:
        jar.load(header)
    except http.cookies.CookieError:
        return ""

    return jar[COOKIE].value if COOKIE in jar else ""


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
