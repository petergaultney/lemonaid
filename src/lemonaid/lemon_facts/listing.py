"""`lemonaid lemon ls`: the lemons with a brief and a live row, and which Codex server each runs on.

A Codex lemon started with `--no-daemon` runs its own server, so the Codex app can't join
its thread; `lemon restart --onto-daemon` moves it onto the shared daemon.
"""

import argparse
import json
import sqlite3
import typing as ty

from .. import brief
from ..harness.codex import location
from ..inbox import db
from ..log import get_logger

_log = get_logger("lemon_facts.listing")


def _server(row: db.Notification) -> str:
    """A Codex lemon's server by its last hook: "daemon", "own", or "" when unknown or not Codex."""
    if not row.channel.startswith("codex:"):
        return ""

    match row.metadata.get(location.DAEMON_KEY):
        case True:
            return "daemon"
        case False:
            return "own"
    return ""


def _entries(conn: sqlite3.Connection) -> list[dict[str, ty.Any]]:
    found = []
    for entry in brief.attached.everything(conn):
        row = entry.notification
        if not entry.channel or row is None or row.is_archived:
            continue

        try:
            lemon_id = brief.identity.from_path(entry.path)
        except (OSError, ValueError) as error:
            _log.warning("Skipping brief %s: %s", entry.path, error)
            continue

        found.append(
            {
                "lemon_id": lemon_id,
                "harness": row.channel.partition(":")[0],
                "server": _server(row),
                "session": row.metadata.get("tmux_session") or entry.tmux_session or "",
                "channel": row.channel,
            }
        )
    return found


def _cmd(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        found = [e for e in _entries(conn) if not args.own_server or e["server"] == "own"]
    if args.json:
        print(json.dumps(found, indent=2))
        return

    for each in found:
        mark = "own server" if each["server"] == "own" else each["server"]
        print("\t".join([each["lemon_id"], each["harness"], mark or "-", each["session"] or "-"]))


def add_parser(lemon_subparsers: argparse._SubParsersAction) -> None:
    parser = lemon_subparsers.add_parser(
        "ls",
        help="List lemons with a brief, marking Codex lemons on their own server",
        description="One line per lemon with an attached brief and a live inbox row: its "
        "Lemon-ID, harness, Codex server and tmux session. A Codex lemon marked `own server` "
        "was started with --no-daemon, so the Codex app can't reply to it; `lemonaid lemon "
        "restart --onto-daemon LEMON` moves it onto Codex's shared daemon. The mark comes "
        "from the lemon's last hook, so a lemon that hasn't run one since this version shows -.",
    )
    parser.add_argument(
        "--own-server", action="store_true", help="Only Codex lemons on their own server"
    )
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(func=_cmd)
