"""Where `stand serve --lan` listens, and with which certificate: on a home network, or, given a
hotspot name and its certificate, on an Android phone's hotspot. There it answers only the hotspot's
gateway, the phone, at the name the user chose. Keeping that name pointed at this machine is the
user's DNS, not ours."""

import datetime
import functools
import ipaddress
import re
import ssl
from collections import abc
from pathlib import Path

from ..log import get_logger
from . import listen
from .pairing import certs, gate, lan

_log = get_logger("stand")

ADDRESS = "{address}"
"""Stands in a hotspot name for this machine's address with dashes: `{address}.sslip.io` names
10.1.2.3 as `10-1-2-3.sslip.io`, so that one wildcard certificate covers every address."""


def hotspot_name(template: str, address: str) -> str:
    return template.replace(ADDRESS, address.replace(".", "-")).lower()


def _is_hotspot_name(template: str, name: str) -> bool:
    dashed = r"\d{1,3}(?:-\d{1,3}){3}"
    pattern = re.escape(template.lower()).replace(re.escape(ADDRESS), dashed)
    return re.fullmatch(pattern, name.lower()) is not None


def context(cert: str | Path, key: str | Path) -> ssl.SSLContext:
    loaded = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    loaded.load_cert_chain(cert, key)
    return loaded


@functools.lru_cache(maxsize=8)
def _loaded(generation: Path) -> ssl.SSLContext:
    """One context per generation, so the place stays the same while it is in use. A failed load
    raises, which the cache doesn't keep, so the next look tries again."""
    return context(generation / certs.CERT, generation / certs.KEY)


def _current_tls(where: Path, name: str, address: str) -> ssl.SSLContext | None:
    generation = certs.generation(where)
    now = datetime.datetime.now(datetime.UTC)
    if generation is None or not certs.covers(generation, name, address, now):
        return None

    return _loaded(generation)


def own_tls(root: Path, name: str, spot: lan.Spot) -> ssl.SSLContext | None:
    """The certificate `stand pair` made for *spot*'s network, if it covers the address there."""
    where = certs.folder(root, spot.router)
    try:
        return _current_tls(where, name.lower(), spot.address)
    except FileNotFoundError:  # a new generation replaced it mid-load
        pass
    except (OSError, ssl.SSLError) as error:
        _log.info("can't load the certificate in %s: %s", where, error)
        return None

    try:
        return _current_tls(where, name.lower(), spot.address)
    except (OSError, ssl.SSLError) as error:
        _log.info("can't load the certificate in %s: %s", where, error)
        return None


def place(
    name: str,
    hotspot: str,
    home_tls: abc.Callable[[lan.Spot], ssl.SSLContext | None],
    hotspot_tls: ssl.SSLContext | None,
) -> listen.Place | None:
    """This machine's address on a home network that *home_tls* has a certificate for, or, given a
    *hotspot* name, on a phone's hotspot, while it is there."""
    spot = lan.here()
    if spot is None:
        return None

    if spot.hotspot:  # never home, even if its router was recorded as home
        if not hotspot or hotspot_tls is None:
            return None

        phone = ipaddress.IPv4Network(spot.gateway)
        hosts = frozenset({hotspot_name(hotspot, spot.address)})
        return listen.Place(
            spot.address, gate.Gate(hosts, phone, pairing=True, secure=True), hotspot_tls
        )

    tls = home_tls(spot) if spot.router in lan.home() else None
    if tls is None:
        return None

    hosts = frozenset({spot.address, name.lower()})
    return listen.Place(
        spot.address, gate.Gate(hosts, spot.network, pairing=True, secure=True), tls
    )


def told(url: str, port: int, hotspot: str, place: listen.Place | None) -> None:
    if place is None:
        where = "a home network or a phone's hotspot" if hotspot else "a home network"
        print(f"Not on {where}: not listening until it is.", flush=True)
        return

    by_name = next((h for h in place.gate.hosts if hotspot and _is_hotspot_name(hotspot, h)), "")
    if by_name:
        print(
            f"Serving the grove at https://{by_name}:{port}/ to the phone whose hotspot this is,"
            " once paired.",
            flush=True,
        )
    else:
        print(f"Serving the grove at {url}/ ({place.address}) to paired browsers.", flush=True)
