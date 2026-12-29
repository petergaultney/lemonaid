"""`lemonaid grove connect`, `disconnect` and `connected`: which other groves this machine shows."""

import argparse
import sys
import time
from pathlib import Path

from ..brief import status
from ..inbox import db, watcher_service
from . import connections, kept, selections, snapshots, stand_client
from .connections import Connection


def _authority(path: str) -> str:
    try:
        ca = Path(path).expanduser().read_text()
        if "PRIVATE KEY" in ca:  # it would be kept here, and could sign for the other machine
            sys.exit(f"{path} holds a private key; --ca takes the authority's certificate, ca.crt")

        if "BEGIN CERTIFICATE" not in ca:
            sys.exit(f"--ca {path} has no certificate in PEM")

        stand_client.trusting(ca)
    except (OSError, ValueError) as error:  # ssl.SSLError is an OSError
        sys.exit(f"--ca {path} can't be read as a certificate: {error}")

    return ca


def _cmd_connect(args: argparse.Namespace) -> None:
    try:
        url = connections.origin(args.url)
        also = connections.origin(args.also) if args.also else ""
        had = next((c for c in connections.listed() if c.url == url), None)
        if args.also is None and had:
            also = had.also
        ca = _authority(args.ca) if args.ca else had.ca if had else ""
        if ca and not url.startswith("https:"):
            sys.exit("--ca is for an https address")

        cookie = stand_client.pair(url, args.code, ca) if args.code else had.cookie if had else ""
        asked = time.time()
        data = stand_client.grove(Connection("", url, "", cookie, ca))
    except ValueError as error:
        sys.exit(str(error))
    except stand_client.Unpaired:
        sys.exit(
            f"{url} answers paired browsers only. Run `lemonaid stand pair` on its machine, then"
            " `lemonaid grove connect` here again with the code it prints."
        )
    except stand_client.Untrusted as error:
        sys.exit(
            f"Can't connect to {url}: {error}. If that machine made its own certificate authority"
            " (docs/stand.md), copy its ca.crt here and pass --ca ca.crt."
        )
    except stand_client.Refused as error:
        sys.exit(f"Can't connect to {url}: {error}")

    chosen = args.name or (had.name if had else "")
    name = snapshots.called(Connection("", url, chosen), data)
    if any(snapshots.name(c) == name and c.url != url for c in connections.listed()):
        sys.exit(
            f"Another connected grove is called {name!r}; pass --name to call this one another"
        )

    connection = connections.save(url, chosen, cookie, ca, also)
    try:
        snapshots.keep(connection, data, asked)
    except ValueError as error:
        sys.exit(f"Connected to {name}, but this lemonaid can't draw it: {error}")

    watcher_service.ensure()
    lemons = sum(len(tree["lemons"]) for block in data["blocks"] for tree in block["trees"])
    print(f"Connected to {name}: {lemons} lemons, found by / in the inbox and the grove.")


def _cmd_disconnect(args: argparse.Namespace) -> None:
    found = snapshots.named(args.grove)
    if len(found) != 1:
        sys.exit(f"No connected grove is called {args.grove!r} (`lemonaid grove connected`)")

    name = snapshots.name(found[0])
    connections.remove(found[0])
    snapshots.forget(found[0])
    with db.connect() as conn:
        selections.forget(conn, found[0].id)
    print(
        f"Disconnected from {name}. To end the pairing as well, revoke it on its machine"
        " with `lemonaid stand devices revoke`."
    )


def _cmd_connected(_args: argparse.Namespace) -> None:
    now = time.time()
    found = connections.listed()
    if not found:
        print("No connected groves.")
        return

    heard = {remote.connection.id: remote.heard for remote in snapshots.read(now)}
    for connection in found:
        problem = snapshots.problem(connection, now)
        last = heard.get(connection.id)
        seen = f", last heard {status.age(now - last)}" if last else ""
        print(
            f"{snapshots.name(connection)}  {connection.url}  "
            + (f"offline{seen}: {problem}" if problem else "online")
        )
    for each in kept.shown():
        print(f"  {each.said}")


def add_parsers(grove_subparsers: argparse._SubParsersAction) -> None:
    connect = grove_subparsers.add_parser(
        "connect",
        help="Show another machine's grove in this one's searches",
        description="Connect to another grove through its stand (`lemonaid stand serve` there), so"
        " that / here finds its lemons. A stand that pairs browsers needs a one-time code from"
        " `lemonaid stand pair` on its machine. Nothing on the other grove changes.",
    )
    connect.add_argument("url", help="the stand's address, such as https://orchard:8770")
    connect.add_argument(
        "code", nargs="?", default="", help="the code `lemonaid stand pair` prints"
    )
    connect.add_argument(
        "--name",
        default="",
        help="what to call it here (default: its own name, else its machine's)",
    )
    connect.add_argument(
        "--also",
        metavar="URL",
        help="another address of the same stand, such as its tailnet one, which other devices"
        " showing this grove open its lemons at first (kept until given again; '' for none)",
    )
    connect.add_argument(
        "--ca",
        default="",
        metavar="CA.CRT",
        help="the certificate authority its stand's certificate comes from, a PEM file, when it"
        " isn't one this machine trusts already; trusted for this grove alone, and kept",
    )
    connect.set_defaults(func=_cmd_connect)

    disconnect = grove_subparsers.add_parser(
        "disconnect", help="Stop showing another machine's grove"
    )
    disconnect.add_argument("grove", help="its name or address")
    disconnect.set_defaults(func=_cmd_disconnect)

    connected = grove_subparsers.add_parser("connected", help="List the connected groves")
    connected.set_defaults(func=_cmd_connected)
