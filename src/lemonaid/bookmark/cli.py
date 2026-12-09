"""`lemonaid mark`: bookmark the terminal you're in, so the inbox and grove can jump to it."""

import argparse
import json
import os
import sqlite3
import sys
from dataclasses import asdict

from ..audit import events
from ..inbox import db, ended
from . import here, marks


def _bookmarks(conn: sqlite3.Connection) -> list[db.Notification]:
    return [
        each
        for each in [*db.get_active(conn), *db.get_snoozed(conn)]
        if marks.is_bookmark(each.channel)
    ]


def _mark(label: str) -> db.Notification:
    switch_source, metadata = here.location()
    name = label or os.path.basename(metadata["cwd"].rstrip("/")) or metadata["cwd"]
    with db.connect() as conn:
        return db.add(
            conn,
            channel=marks.channel_for(switch_source, metadata),
            message=metadata["cwd"],
            name=name,
            metadata={**metadata, "name_source": "user"},
            switch_source=switch_source,
            status="read",
        )


def _removed(target: str) -> db.Notification:
    """Archive the bookmark *target* names (channel or name), or the caller's own terminal's."""
    with db.connect() as conn:
        bookmarks = _bookmarks(conn)
        if target:
            found = [each for each in bookmarks if target in (each.channel, each.name)]
        else:
            channel = marks.channel_for(*here.location())
            found = [each for each in bookmarks if each.channel == channel]
        if not found:
            raise LookupError(
                f"No bookmark {target!r}" if target else "This terminal has no bookmark"
            )
        if len(found) > 1:
            raise LookupError(f"Several bookmarks are named {target!r}; give a channel")

        db.archive_channel(conn, found[0].channel, "unmarked", cause=ended.ARCHIVED, by="user")
    events.record("inbox-archive", found[0].channel, "unmarked")
    return found[0]


def _cmd_mark(args: argparse.Namespace) -> None:
    try:
        if args.list:
            with db.connect() as conn:
                bookmarks = _bookmarks(conn)
            print(
                json.dumps([asdict(each) for each in bookmarks])
                if args.json
                else "\n".join(f"{each.channel}  {each.name}  {each.message}" for each in bookmarks)
                or "No bookmarks."
            )
            return

        if args.remove is not None:
            gone = _removed(args.remove)
            print(
                json.dumps({"channel": gone.channel, "removed": gone.name})
                if args.json
                else f"Removed bookmark {gone.name}"
            )
            return

        made = _mark(args.label)
    except LookupError as error:
        print(f"lemonaid mark: {error}", file=sys.stderr)
        raise SystemExit(1) from error

    if args.json:
        print(json.dumps({"channel": made.channel, "name": made.name}))
    else:
        print(f"Bookmarked this terminal as {made.name} ({made.channel})")


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "mark", help="Bookmark this terminal so the inbox and grove can jump to it"
    )
    parser.add_argument("label", nargs="?", default="", help="Its name in the inbox and grove")
    parser.add_argument(
        "--remove",
        nargs="?",
        const="",
        default=None,
        metavar="BOOKMARK",
        help="Remove a bookmark, by channel or name; this terminal's with no argument",
    )
    parser.add_argument("--list", action="store_true", help="List bookmarks")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(func=_cmd_mark)
