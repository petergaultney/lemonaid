"""`lemonaid stand pair` and `lemonaid stand devices`: pairing a browser with `stand serve`, and
the browsers paired."""

import argparse
import datetime
import sys
import time
import urllib.parse

try:
    import segno
except ImportError:  # the `pair` extra
    segno = None  # type: ignore[assignment]

from .. import lan_place
from . import certs, codes, devices, lan, network_ca, store

_DAY = 24 * 60 * 60
SERVED_FILE = "served.json"  # where `stand serve` says it serves, for `pair`'s link


def _located() -> lan.Spot:
    spot = lan.here()
    if spot is None:
        sys.exit("Can't find this network's router yet; try again in a few seconds")

    return spot


def _home_checked(spot: lan.Spot, new_home: bool, add_home: bool, pair: str) -> None:
    """Records this network's router as home if none is yet, or as *new_home* or *add_home* say;
    refuses to pair on another network."""
    home = lan.home()
    if home and spot.router not in home and not (new_home or add_home):
        sys.exit(
            "This isn't a home network `stand pair` recorded. If the router is new, run"
            f" `{pair} --new-home`; to keep the others and add this one, `--add-home`."
        )
    if new_home or spot.router not in home:
        lan.record_home(spot.router, keep_others=not new_home)
        print("Recorded this network's router as home: the stand serves only at home.")
    if new_home:
        certs.forget(store.folder() / certs.FOLDER, lan.home())


def _on_hotspot(spot: lan.Spot, served: dict, args: argparse.Namespace) -> bool:
    """Whether this pairing is on a phone's hotspot rather than at home; a hotspot is never home."""
    if not spot.hotspot:
        return False

    if args.new_home or args.add_home:
        sys.exit("This is a phone's hotspot, which is never recorded as home.")
    if not served.get("hotspot_name"):
        sys.exit(
            "This is a phone's hotspot, and `stand serve --lan` serves one only with"
            " --hotspot-name, --hotspot-cert and --hotspot-key (docs/stand.md, \"On a phone's"
            ' hotspot").'
        )
    return True


def _at(url: str, address: str) -> str:
    """*url* with *address* in place of its host name."""
    parts = urllib.parse.urlsplit(url)
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{address}{port}"


def _chosen(served: dict, home: bool) -> dict:
    """The server to pair with: the first, or with *home* the one on the local network."""
    if not home:
        return served

    found = next((s for s in (served, served.get("second", {})) if s.get("lan")), None)
    if found is None:
        sys.exit("Start `lemonaid stand serve --lan` first, so pairing knows its address")

    return found


def _cmd_pair(args: argparse.Namespace) -> None:
    if args.lasts < 1:
        sys.exit("--lasts takes a whole number of days, at least 1")

    kept = store.read(SERVED_FILE)
    served = _chosen(kept, args.lan)
    url = (args.url or served.get("url", "")).rstrip("/")
    if not url and kept.get("second"):
        sys.exit(
            "Pass --url with the address browsers reach the first server at, or --lan to pair with"
            " the one on the local network"
        )
    if not url:
        sys.exit(
            "Start `lemonaid stand serve --lan` (or `--pair`) first, so pairing knows its address,"
            " or pass --url"
        )
    by_address, either = url, ""
    if served.get("lan"):
        pair = f"lemonaid stand pair{' --lan' if args.lan else ''}"
        spot = _located()
        if _on_hotspot(spot, served, args):
            if not args.url:
                hotspot = lan_place.hotspot_name(served["hotspot_name"], spot.address)
                url = by_address = _at(url, hotspot)
        else:
            _home_checked(spot, args.new_home, args.add_home, pair)
            if served.get("own_tls"):
                parts = urllib.parse.urlsplit(served["url"])
                network_ca.trusted(
                    store.folder() / certs.FOLDER,
                    spot,
                    parts.hostname or "",
                    (parts.port or 443) + 1,
                    args.ca,
                    sys.stdin.isatty(),
                )
            if not args.url:  # many phones can't look up a .local name
                by_address = _at(url, spot.address)
                either = f" (or {by_address}/pair)"

    issued = codes.issue(time.time(), args.label, args.lasts * _DAY, args.view_only)
    until = datetime.datetime.fromtimestamp(issued.expires).strftime("%H:%M")
    if args.view_only:
        print(
            f"On the other machine: lemonaid grove connect {by_address} {issued.typed}\n"
            "It can then list this grove's lemons and do nothing else here. The code works once,"
            f" until {until}; the machine stays paired until it goes {args.lasts} days unused."
        )
        return

    if segno is None:
        print(
            "No QR code without the `pair` extra (uv tool install 'lemonaid-inbox[pair]'):"
            f" on a phone, open {by_address}/pair and type the code."
        )
    else:
        segno.make(f"{by_address}/pair#{issued.long}", error="m").terminal(compact=True)
        print("\nPhone: scan the code above.")
    print(
        f"Computer: open {url}/pair{either} and type"
        f" {issued.typed}\n"
        f"Either pairs one browser, once, until {until}; it stays paired until it goes"
        f" {args.lasts} days unused."
    )


def _when(at: float) -> str:
    return datetime.datetime.fromtimestamp(at).strftime("%Y-%m-%d %H:%M")


def _cmd_devices(args: argparse.Namespace) -> None:
    found = devices.listed(time.time())
    if not found:
        print("No paired devices.")
        return

    width = max(len(d.label) for d in found)
    print(f"{'ID':<8}{'DEVICE':<{width + 2}}{'PAIRED':<18}{'LAST USED':<18}EXPIRES IF UNUSED")
    for d in found:
        print(
            f"{d.id:<8}{d.label:<{width + 2}}{_when(d.paired):<18}{_when(d.seen):<18}"
            f"{_when(d.expires)}{'  view only' if d.view_only else ''}"
        )


def _cmd_revoke(args: argparse.Namespace) -> None:
    if not args.all and not args.ids:
        sys.exit("Name the devices to revoke (`lemonaid stand devices` lists them), or pass --all")

    gone = devices.revoke(None if args.all else set(args.ids))
    for d in gone:
        print(f"Revoked {d.id} ({d.label})")
    missing = set(args.ids) - {d.id for d in gone}
    if missing:
        sys.exit(f"No paired device with id {', '.join(sorted(missing))}")
    if not gone:
        print("No paired devices.")


def add_parsers(grove_subparsers: argparse._SubParsersAction) -> None:
    pair = grove_subparsers.add_parser(
        "pair",
        help="Show a one-time code that pairs a browser with `stand serve`",
        description="Show a QR code for a phone, and a link and short code for a computer. Either"
        " pairs one browser, once, within 5 minutes; a new code cancels the last. On the home"
        " network (`stand serve --lan`), the first pairing records this network's router as home;"
        " on a phone's hotspot, it pairs that phone.",
    )
    pair.add_argument("--label", default="", help="the device's name (default: from its browser)")
    pair.add_argument(
        "--lasts",
        type=int,
        default=devices.LASTS_SECONDS // _DAY,
        metavar="DAYS",
        help="how long the device stays paired without being used (default: %(default)s)",
    )
    pair.add_argument(
        "--view-only",
        action="store_true",
        help="let the device list this grove's lemons and do nothing else, for another machine's"
        " `lemonaid grove connect`",
    )
    pair.add_argument(
        "--url", default="", help="the grove's address for the link (default: where it serves)"
    )
    pair.add_argument(
        "--lan",
        action="store_true",
        help="pair with the local-network server, on a machine that runs it as a second one",
    )
    pair.add_argument(
        "--new-home",
        action="store_true",
        help="record this network's router as home in place of those recorded",
    )
    pair.add_argument(
        "--add-home",
        action="store_true",
        help="record this network's router as home beside those recorded",
    )
    pair.add_argument(
        "--ca",
        action="store_true",
        help="offer this network's CA for another device to trust, as a new home's first pairing"
        " does (only when `stand serve --lan` makes its own certificates)",
    )
    pair.set_defaults(func=_cmd_pair)

    listed = grove_subparsers.add_parser(
        "devices",
        help="List the browsers paired with `stand serve`, or revoke them",
        description="A paired browser stays paired until it is revoked or goes unused for as long"
        " as `stand pair --lasts` said (7 days by default).",
    )
    listed.set_defaults(func=_cmd_devices)
    revoke = listed.add_subparsers(dest="action").add_parser(
        "revoke", help="Unpair devices by id, or every device with --all"
    )
    revoke.add_argument("ids", nargs="*", help="ids from `lemonaid stand devices`")
    revoke.add_argument("--all", action="store_true", help="unpair every device")
    revoke.set_defaults(func=_cmd_revoke)
