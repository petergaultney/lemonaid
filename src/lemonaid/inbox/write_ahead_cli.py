"""`lemonaid inbox write-ahead`: show or switch how the inbox database keeps its journal."""

import argparse
import sqlite3
import sys
import typing as ty

from . import db, write_ahead

_IN_THE_WAY = {
    "on": "Another process kept it busy; try again.",
    "off": "Every other process using it has to stop first: inboxes, grove windows and watchers.",
}


def _cmd(args: argparse.Namespace) -> None:
    if args.mode == "on" and write_ahead.can_corrupt(sqlite3.sqlite_version_info):
        sys.exit(
            f"Not switched: this Python's SQLite, {sqlite3.sqlite_version}, can corrupt a"
            f" write-ahead database. Run lemonaid on a Python with {write_ahead.SAFE}."
        )

    with db.connect() as conn:
        if args.mode:
            try:
                write_ahead.switch(conn, args.mode == "on")
            except sqlite3.OperationalError as error:
                sys.exit(f"Not switched: {error}. {_IN_THE_WAY[args.mode]}")

        print(f"write-ahead logging is {'on' if write_ahead.is_on(conn) else 'off'}")
    if args.mode == "on":
        print(
            f"Every program that writes to this database now needs {write_ahead.SAFE}: an older"
            " one can, rarely, corrupt it. Only this Python's was checked.\n"
            "Back the database up through SQLite, not with cp (docs/recovery.md)."
        )


def add_parser(subparsers: ty.Any) -> None:
    parser = subparsers.add_parser(
        "write-ahead",
        help="Show or switch write-ahead logging, which keeps readers from waiting for writers",
    )
    parser.add_argument("mode", nargs="?", choices=("on", "off"), help="Leave out to show it")
    parser.set_defaults(func=_cmd)
