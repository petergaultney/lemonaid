"""`lemonaid lemon untrack|track`: stop lemonaid tracking a running lemon, or start again."""

import argparse
import json
import sys
import typing as ty

from . import brief, untracked
from .brief import attached
from .inbox import db


def _fail(args: argparse.Namespace, error: str) -> ty.NoReturn:
    if args.json:
        print(json.dumps({"error": error}))
    else:
        print(error, file=sys.stderr)
    raise SystemExit(1)


def _channel(args: argparse.Namespace) -> str:
    if args.use_self:
        try:
            with db.connect() as conn:
                return brief.lemon.self_channel(conn, args.channel or "")
        except LookupError as error:
            _fail(args, str(error))

    return args.lemon


def _cmd_untrack(args: argparse.Namespace) -> None:
    channel = _channel(args)
    with db.connect() as conn:
        if attached.by_channel(conn, [channel]).get(channel):
            _fail(
                args,
                f"{channel} has a brief attached, so it is a tracked lemon's work; "
                "untrack only a lemon started to try something out",
            )

        removed = untracked.forget(conn, channel)

    if args.json:
        print(json.dumps({"channel": channel, "removed": removed, "error": None}))
    else:
        print(f"untracked {channel}: dropped {removed} records; lemonaid will record no more")


def _cmd_track(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        lifted = untracked.unmark(conn, args.lemon)

    if args.json:
        print(json.dumps({"channel": args.lemon, "tracked": lifted, "error": None}))
    elif lifted:
        print(f"{args.lemon} is tracked again from its next hook")
    else:
        print(f"{args.lemon} was not untracked")


def add_parser(lemon_subparsers: argparse._SubParsersAction) -> None:
    untrack = lemon_subparsers.add_parser(
        "untrack",
        help="Stop tracking a running lemon: remove it from the inbox, grove, stand and groups",
        description="Deletes everything lemonaid recorded of the lemon's channel (inbox rows, "
        "pin, emoji, group, parent and tree links, and the channel a brief archived or handed off to) and marks the channel so its hooks record "
        "nothing from then on, across hook calls and watcher restarts. The deleted records "
        "do not come back; `track` only lets the lemon be recorded again. Refused for a lemon "
        "with a brief attached. A lemon started with `lemon start --untracked` needs none of this.",
    )
    target = untrack.add_mutually_exclusive_group(required=True)
    target.add_argument("--self", dest="use_self", action="store_true", help="This lemon")
    target.add_argument(
        "lemon", nargs="?", help="A channel, as `lemonaid key` prints it: claude:<session id>"
    )
    untrack.add_argument("--channel", help="This lemon's channel, overriding self detection")
    untrack.add_argument("--json", action="store_true", help="Print the result as JSON")
    untrack.set_defaults(func=_cmd_untrack)

    track = lemon_subparsers.add_parser(
        "track",
        help="Let an untracked lemon's channel be recorded again, from its next hook",
    )
    track.add_argument("lemon", help="The channel `untrack` marked")
    track.add_argument("--json", action="store_true", help="Print the result as JSON")
    track.set_defaults(func=_cmd_track)
