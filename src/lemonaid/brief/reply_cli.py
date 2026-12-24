"""`brief reply`: what a lemon says in a thread its user started from the brief view."""

import argparse
import datetime
import sys

from ..inbox import db
from . import command, created, threads, verbs_cli


def _number(value: str) -> int:
    return int(value.strip().lower().removeprefix("t"))


def _cmd(args: argparse.Namespace) -> None:
    text = sys.stdin.read() if args.markdown == "-" else args.markdown
    with db.connect() as conn:
        who = created.by(conn) or "lemon"
    at = datetime.datetime.now()
    verbs_cli.edited(args, lambda brief: threads.replied(brief, args.number, text, who, at))


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = command.parser(
        subparsers,
        "reply",
        f"Reply in a thread your user started, in the brief's `## {threads.HEADING}`",
    )
    parser.add_argument("number", type=_number, help="The thread's number, such as 3 or T3")
    parser.add_argument("markdown", help="What to say; - reads it from stdin")
    parser.set_defaults(func=_cmd)
