"""Whether a command that opens a tmux session also takes the user's terminal to it.

A lemon's command has no terminal of its own, so `switch-client` would move whichever
client was used last: the user's, wherever they are.
"""

import argparse
import sys

from ..audit import actor


def add_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "-d",
        "--detach",
        action="store_true",
        help="Don't switch to the session (the default when a lemon runs this)",
    )
    group.add_argument(
        "--switch",
        action="store_true",
        help="Switch to the session even though a lemon runs this: the user asked to go there",
    )


def wanted(args: argparse.Namespace) -> bool:
    if args.switch or args.detach:
        return args.switch

    if actor.in_lemon_session():
        print(
            "Not switching the terminal to the session, because a lemon ran this. "
            "Pass --switch if the user asked to be taken there.",
            file=sys.stderr,
        )
        return False

    return True
