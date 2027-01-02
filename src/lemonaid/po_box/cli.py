"""`lemonaid po-box list`: who has a PO box, so a teammate can address one; `keys`: refetch
trusted users' GitHub keys now, after one of them adds or removes a key, and accept new ones."""

import argparse
import datetime
import sys

from .. import po_box_config
from ..config import load_config
from . import cards, github_keys, key_pins


def cmd_list(args: argparse.Namespace) -> None:
    config = load_config().po_box
    folders = po_box_config.attached(config)
    if not folders:
        print(
            po_box_config.outside_sandbox(config)
            or "PO boxes aren't set up: set [po-box] root to a shared folder",
            file=sys.stderr,
        )
        raise SystemExit(1)

    now = datetime.datetime.now(datetime.UTC)
    for folder in folders:
        for card in cards.everyone(folder.root):
            if card.expired(now) and not args.all:
                continue

            expired = " (expired)" if card.expired(now) else ""
            print(f"{card.address}\t{card.area}\t{card.title}{expired}\t{folder.root}")


def cmd_keys(args: argparse.Namespace) -> None:
    config = load_config().po_box
    trusted = config.trust | ({config.github} if config.github else set())
    if not trusted:
        print("No one is trusted: set [po-box] trust = { github = [...] }", file=sys.stderr)
        raise SystemExit(1)

    if strangers := sorted(set(args.login) - trusted):
        print(f"Not trusted, so never fetched: {', '.join(strangers)}", file=sys.stderr)
        raise SystemExit(1)

    if args.accept and not config.pin_keys:
        print(
            "Keys aren't pinned, so there is nothing to accept: see [po-box] pin_keys",
            file=sys.stderr,
        )
        raise SystemExit(1)

    logins = args.login or sorted(trusted)

    failed = False
    for login in logins:
        try:
            found = github_keys.refresh(login, github_keys.cache_dir(), github_keys.from_github)
        except OSError as error:
            print(f"{login}: not refetched ({error}); the cached keys stay", file=sys.stderr)
            failed = True
        else:
            note = ""
            if config.pin_keys:
                pins = key_pins.pins_dir()
                if args.accept:
                    key_pins.pin(login, found, pins)
                if waiting := len(found) - len(key_pins.accepted(login, found, pins)):
                    note = f", {waiting} not accepted (--accept accepts them)"
            print(f"{login}: {len(found)} key{'' if len(found) == 1 else 's'}{note}")

    if failed:
        raise SystemExit(1)


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "po-box",
        help="List the lemons with PO boxes in the shared folders",
        description="A lemon whose brief says `PO box: yes` has a PO box; send to one with "
        "`lemonaid tell <owner>/<lemon>`.",
    )
    commands = parser.add_subparsers(dest="po_box_command", required=True)
    listing = commands.add_parser(
        "list", help="Print each PO box's address, area, title and shared folder"
    )
    listing.add_argument("--all", action="store_true", help="Include expired registrations")
    listing.set_defaults(func=cmd_list)
    refetch = commands.add_parser(
        "keys",
        help="Refetch trusted users' SSH keys from GitHub now",
        description="Keys are refetched daily; run this after someone adds or removes a key.",
    )
    refetch.add_argument(
        "login", nargs="*", help="Trusted GitHub users to refetch (default: all of them)"
    )
    refetch.add_argument(
        "--accept", action="store_true", help="With pin_keys, accept each user's current keys"
    )
    refetch.set_defaults(func=cmd_keys)
