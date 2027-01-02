"""`lemonaid stand`: lemonaid in a browser, for a machine reached over a network."""

__lazy_modules__ = ["lemonaid.stand.server"]

import argparse
import functools
import sqlite3
import ssl
import sys
import time
import urllib.parse
from collections import abc

from .. import grove_name
from ..config import load_config
from ..inbox import db
from . import icons, lan_place, listen, tailnet
from .pairing import certs, devices, gate, lan, store
from .pairing import cli as pairing_cli
from .server import serve

DEFAULT_PORT = 8770
_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
EVERY_SECONDS = 5.0  # how often the home-network server checks where the laptop is


def _told_tailnet(url: str, place: listen.Place | None) -> None:
    if place is not None and place.gate.pairing:
        print(f"Serving the grove at {url}/ to paired browsers.", flush=True)
    elif place is not None:
        print(
            f"Serving the grove at {url}/ with no login: anyone who reaches this address controls"
            " the grove",
            flush=True,
        )


def _tls(args: argparse.Namespace) -> ssl.SSLContext | None:
    if bool(args.cert) != bool(args.key):
        sys.exit("--cert and --key go together")
    if not (bool(args.hotspot_cert) == bool(args.hotspot_key) == bool(args.hotspot_name)):
        sys.exit("--hotspot-name, --hotspot-cert and --hotspot-key go together")
    if args.hotspot_cert and not args.lan:
        sys.exit("--hotspot-cert goes with --lan")
    if not args.cert:
        return None

    return lan_place.context(args.cert, args.key)


def _lan_places(
    args: argparse.Namespace, name: str, tls: ssl.SSLContext | None
) -> abc.Callable[[], listen.Place | None]:
    """Where `serve --lan` listens: with the flags' certificate on every home network, or without
    one, with the certificate `stand pair` made for each."""
    if tls is None and certs.x509 is None:
        sys.exit(certs.MISSING)

    home_tls = (
        (lambda spot: tls)
        if tls
        else functools.partial(lan_place.own_tls, store.folder() / certs.FOLDER, name)
    )
    hotspot = lan_place.context(args.hotspot_cert, args.hotspot_key) if args.hotspot_cert else None
    return functools.partial(lan_place.place, name, args.hotspot_name, home_tls, hotspot)


def _given(args: argparse.Namespace) -> grove_name.GroveName:
    """The name and color the flags give, the color as `#rrggbb` (the pages read only that form)."""
    if not args.color:
        return grove_name.GroveName(args.name.strip())

    try:
        rgb = icons.hex_rgb(args.color)
    except ValueError as error:
        sys.exit(f"--color: {error}")

    return grove_name.GroveName(args.name.strip(), "#{:02x}{:02x}{:02x}".format(*rgb))


def _name_once(conn: sqlite3.Connection, given: grove_name.GroveName) -> None:
    """Gives the grove the flags' name and color if it has neither yet; a grove already named keeps
    what it was given from its pages, its window or an earlier `serve`."""
    if given == grove_name.UNNAMED:
        return

    named = grove_name.read(conn)
    if named == grove_name.UNNAMED:
        grove_name.save(conn, given.name, given.color)
    elif named != given:
        print(
            f"The grove is already named {named.name or '(no name)'} {named.color}; --name and"
            " --color only name a grove that has neither. Change it from the grove's pages."
        )


def _pushable(none: bool, paired: bool) -> abc.Callable[[], abc.Container[str]] | None:
    """The devices notifications may go to: none, the paired ones, or None for every one."""
    if none:
        return tuple

    return (lambda: devices.pushable(time.time())) if paired else None


def _note_served(
    url: str, lan: bool, second: bool, hotspot_name: str = "", own_tls: bool = False
) -> None:
    """Keep where this server is, for `stand pair` and for links from this machine's terminals."""
    where = {"url": url, "lan": lan, "hotspot_name": hotspot_name, "own_tls": own_tls}
    with store.changing(pairing_cli.SERVED_FILE) as served:
        if second:
            served["second"] = where
            if served.get("url") == url or (lan and served.get("lan")):
                del served["url"]  # from when it ran as the only server
                served["lan"] = False
        elif urllib.parse.urlsplit(url).hostname in _LOOPBACK:  # for terminal links, not pairing
            served.update(local=url)
        else:
            served.update(where)
            if lan and served.get("second", {}).get("lan"):  # from when it ran as the second
                del served["second"]


def _cmd_serve(args: argparse.Namespace) -> None:
    config = load_config()
    with db.connect() as conn:
        _name_once(conn, _given(args))
    tls = _tls(args)
    if args.lan:
        name = lan.local_name()
        url = f"https://{name}:{args.port}"
        places = _lan_places(args, name, tls)
        told = functools.partial(lan_place.told, url, args.port, args.hotspot_name)
        pair = f"lemonaid stand pair{' --lan' if args.no_push else ''}"
        if not lan.home():
            print(f"Run `{pair}` at home to record it as home and pair a browser.")
        elif tls is None:
            print(f"On a new network, `{pair} --add-home` makes it a home.")
        print(f"Waiting for a home network to serve at {url}/ ...", flush=True)
    else:
        host = args.host or tailnet.address()
        if not host:
            sys.exit(
                "No Tailscale address found; pass --host to choose where to listen, or --lan for"
                " the home network"
            )
        url = f"{'https' if tls else 'http'}://{host}:{args.port}"
        hosts = tailnet.names(host, frozenset(args.also_host))
        place = listen.Place(host, gate.Gate(hosts, pairing=args.pair, secure=tls is not None), tls)
        places, told = (lambda: place), functools.partial(_told_tailnet, url)

    _note_served(
        url,
        args.lan,
        args.no_push,
        args.hotspot_name if args.lan else "",
        own_tls=args.lan and tls is None,
    )
    serve(
        config,
        places,
        args.port,
        told,
        EVERY_SECONDS,
        _pushable(args.no_push, args.lan or args.pair),
    )


def _add_serve(subparsers: argparse._SubParsersAction) -> None:
    serve = subparsers.add_parser(
        "serve",
        help="Serve lemonaid to a browser, on this machine's tailnet address or the home network",
        description="Serve lemonaid to a browser. Without --lan or --pair there is no login:"
        " anyone who can reach the address controls the grove, so listen only on a private"
        " network you control, such as a tailnet, or on 127.0.0.1. With --lan, it serves only"
        " paired browsers on the home network, and only while this machine is there.",
    )
    where = serve.add_mutually_exclusive_group()
    where.add_argument(
        "--host", default="", help="address to listen on (default: `tailscale ip -4`)"
    )
    where.add_argument(
        "--lan",
        action="store_true",
        help="listen on the home network's address, for browsers paired with `stand pair`",
    )
    serve.add_argument(
        "--pair",
        action="store_true",
        help="serve only browsers paired with `stand pair` (always on with --lan)",
    )
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve.add_argument(
        "--also-host",
        action="append",
        default=[],
        metavar="NAME",
        help="another name browsers reach this server by, besides its address and MagicDNS name;"
        " a request naming any other is refused (repeatable)",
    )
    serve.add_argument(
        "--no-push",
        action="store_true",
        help="send no push notifications, for a second server on a machine whose first, run with"
        " --pair, sends them",
    )
    serve.add_argument(
        "--cert",
        default="",
        help="the HTTPS certificate, a PEM file (default with --lan: the one `stand pair` made for"
        " the network)",
    )
    serve.add_argument("--key", default="", help="the certificate's private key, a PEM file")
    serve.add_argument(
        "--hotspot-name",
        default="",
        help="with --lan, also serve the phone whose Android hotspot this machine is tethered to,"
        " at this name, which your DNS points here; {address} in it is this machine's address with"
        " dashes (e.g. {address}.sslip.io)",
    )
    serve.add_argument(
        "--hotspot-cert", default="", help="the hotspot name's certificate, a PEM file"
    )
    serve.add_argument(
        "--hotspot-key", default="", help="the hotspot certificate's private key, a PEM file"
    )
    serve.add_argument(
        "--name",
        default="",
        help="the grove's name: what a phone calls it installed as an app, and what every view of"
        " it shows; given only to a grove that has no name or color yet (default: lemonaid)",
    )
    serve.add_argument(
        "--color",
        default="",
        help="the color, such as #3a7bd5, of the grove's icons and a phone's bar above its pages,"
        " to tell two installed groves apart; given only to a grove that has no name or color yet"
        " (default: the lemon's own yellow)",
    )
    serve.set_defaults(func=_cmd_serve)


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "stand",
        help="Serve lemonaid to browsers on other devices, such as a phone",
        description="Serve the grove and each lemon's page to a browser, and pair browsers with"
        " it. See docs/stand.md.",
    )
    stand_subparsers = parser.add_subparsers(dest="stand_command", required=True)
    _add_serve(stand_subparsers)
    pairing_cli.add_parsers(stand_subparsers)
