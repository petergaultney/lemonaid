"""`lemonaid lemon open-beside` runs a command in a new window or tab beside a lemon, and
`lemonaid lemon where` says where a lemon runs."""

import argparse
import dataclasses
import json
import sys
import typing as ty
from pathlib import Path

from ..brief import lemon, store
from ..inbox import db
from . import location, pick


def _row(target: str) -> db.Notification:
    with db.connect() as conn:
        found = db.get_by_channel(conn, target, unread_only=False)
        if found is None:
            found = lemon.attachment(conn, target, claim_pending=False).notification
    if found is None or found.status == "archived":
        raise LookupError(f"No active lemon for {target!r}")

    return found


def _directory(given: str, row: db.Notification) -> Path:
    directory = Path(given or row.metadata.get("cwd") or Path.cwd()).expanduser()
    if not directory.is_dir():
        raise ValueError(f"No directory {directory}")

    return directory


def _fail(error: Exception, command: str) -> ty.NoReturn:
    print(f"lemonaid lemon {command}: {error}", file=sys.stderr)
    raise SystemExit(1) from error


def _cmd_open_beside(args: argparse.Namespace) -> None:
    try:
        row = _row(args.lemon)
        front_end = pick.named(row.switch_source)
        if front_end is None or front_end.run_beside is None:
            raise ValueError(
                f"lemonaid can't open a window beside a lemon in {row.switch_source or 'no terminal'}"
            )

        opened, error = front_end.run_beside(row.metadata, args.command, _directory(args.cwd, row))
        if opened is None:
            raise ValueError(error)
    except (LookupError, ValueError, store.ChangedUnderneath) as error:
        _fail(error, "open-beside")

    print(f"opened {opened.where}")
    if not args.focus:
        return

    if front_end.focus is None:
        refused = f"lemonaid can't bring a pane forward in {row.switch_source}"
    else:
        refused = front_end.focus(opened.instance, opened.pane)
    if refused:
        print(f"Warning: not brought forward: {refused}", file=sys.stderr)


def _cmd_where(args: argparse.Namespace) -> None:
    try:
        row = _row(args.lemon)
    except (LookupError, store.ChangedUnderneath) as error:
        _fail(error, "where")
    found = location.of(row.metadata, row.switch_source or "")
    if args.json:
        print(json.dumps(dataclasses.asdict(found)))
        return

    named = [f"{name} {value}" for name, value in dataclasses.asdict(found).items() if value]
    print(", ".join(named) or "nowhere recorded")


def add_parser(lemon_subparsers: argparse._SubParsersAction) -> None:
    where = lemon_subparsers.add_parser(
        "where",
        help="Where a lemon runs: its terminal, workspace and pane",
        description="Print the location lemonaid recorded for a lemon: its front end (tmux, "
        "wezterm, cmux, plain, or empty when nothing is recorded), the instance (tmux "
        "server or WezTerm GUI socket), workspace (tmux session or WezTerm workspace), slot "
        "(tmux window), pane and tty. A field lemonaid has no value for is empty.",
    )
    where.add_argument("lemon", help="A Lemon-ID, channel, or attached brief name")
    where.add_argument("--json", action="store_true", help="One JSON object")
    where.set_defaults(func=_cmd_where)

    parser = lemon_subparsers.add_parser(
        "open-beside",
        help="Run a command in a new window or tab beside a lemon",
        description="Run COMMAND in a new window of the tmux session a lemon runs in, right after "
        "the lemon's own window, or in a new tab of its WezTerm window. No shell runs it. "
        "A tmux window opens in the background; WezTerm makes the new tab the active one in "
        "its window. --focus brings it forward, when you run this "
        "from a pane of the same tmux server or WezTerm instance.",
    )
    parser.add_argument("lemon", help="A Lemon-ID, channel, or attached brief name")
    parser.add_argument(
        "command", nargs="+", metavar="COMMAND", help="The command and its arguments, after --"
    )
    parser.add_argument("--cwd", default="", help="Where it runs (default: the lemon's directory)")
    parser.add_argument("--focus", action="store_true", help="Bring the new window forward")
    parser.set_defaults(func=_cmd_open_beside)
