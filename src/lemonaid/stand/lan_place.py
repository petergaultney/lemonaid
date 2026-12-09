"""Where `stand serve --lan` listens: on the home network, or, given a hotspot name and its
certificate, on an Android phone's hotspot. There it answers only the hotspot's gateway, the phone,
at the name the user chose. Keeping that name pointed at this machine is the user's DNS, not ours."""

import ipaddress
import re
import ssl

from . import listen
from .pairing import gate, lan

ADDRESS = "{address}"
"""Stands in a hotspot name for this machine's address with dashes: `{address}.sslip.io` names
10.1.2.3 as `10-1-2-3.sslip.io`, so that one wildcard certificate covers every address."""


def hotspot_name(template: str, address: str) -> str:
    return template.replace(ADDRESS, address.replace(".", "-")).lower()


def _is_hotspot_name(template: str, name: str) -> bool:
    dashed = r"\d{1,3}(?:-\d{1,3}){3}"
    pattern = re.escape(template.lower()).replace(re.escape(ADDRESS), dashed)
    return re.fullmatch(pattern, name.lower()) is not None


def answer_hotspot_names(home: ssl.SSLContext, hotspot: ssl.SSLContext, template: str) -> None:
    """Has *home* answer a TLS handshake for a hotspot name with *hotspot*'s certificate."""

    def chosen(connection: ssl.SSLObject, server_name: str | None, _: ssl.SSLContext) -> None:
        if server_name and _is_hotspot_name(template, server_name):
            connection.context = hotspot

    home.sni_callback = chosen


def place(name: str, secure: bool, hotspot: str) -> listen.Place | None:
    """This machine's address on the home network, or, given a *hotspot* name, on a phone's
    hotspot, while it is there."""
    spot = lan.here()
    if spot is None:
        return None

    if spot.hotspot:  # never home, even if its router was recorded as home
        if not hotspot:
            return None

        phone = ipaddress.IPv4Network(spot.gateway)
        hosts = frozenset({hotspot_name(hotspot, spot.address)})
        return spot.address, gate.Gate(hosts, phone, pairing=True, secure=secure)

    if spot.router in lan.home():
        hosts = frozenset({spot.address, name.lower()})
        return spot.address, gate.Gate(hosts, spot.network, pairing=True, secure=secure)

    return None


def told(url: str, port: int, hotspot: str, place: listen.Place | None) -> None:
    if place is None:
        where = "the home network or a phone's hotspot" if hotspot else "the home network"
        print(f"Not on {where}: not listening until it is.", flush=True)
        return

    by_name = next((h for h in place[1].hosts if hotspot and _is_hotspot_name(hotspot, h)), "")
    if by_name:
        print(
            f"Serving the grove at https://{by_name}:{port}/ to the phone whose hotspot this is,"
            " once paired.",
            flush=True,
        )
    else:
        print(f"Serving the grove at {url}/ ({place[0]}) to paired browsers.", flush=True)
