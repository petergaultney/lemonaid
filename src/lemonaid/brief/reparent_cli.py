"""`brief reparent`: hand a child to another lemon, so the new parent's watchers and cleanup apply."""

import argparse
import json
import sqlite3
import sys

from ..audit import events
from ..inbox import db
from ..lineage import links
from ..messages import tell_delivery
from . import lemon, parent, store

_NO_BRIEF = "no brief file to update; only the parent link changed"


def sync_file(conn: sqlite3.Connection, child: str, new_parent: str) -> str:
    """Make *child*'s brief file name *new_parent* ("" for none); a note when there is no file."""
    path = lemon.brief_of(conn, child)
    if path is None or not path.is_file():
        return _NO_BRIEF

    store.edit(path, lambda text: parent.with_parent(text, new_parent))
    return ""


def _restore(conn: sqlite3.Connection, child: str, old_parent: str) -> None:
    """Undo the link change after the brief could not be written."""
    if old_parent:
        links.set_parent(conn, child, old_parent)
    else:
        links.clear_parent(conn, child)


def _fail(args: argparse.Namespace, error: str) -> None:
    print(
        json.dumps({"error": error}) if args.json else error, file=None if args.json else sys.stderr
    )
    raise SystemExit(1)


def _tell(conn: sqlite3.Connection, to: str, body: str, sender: str) -> str:
    """ "" once *body* is queued for the lemon *to*, else why it was not."""
    try:
        delivery = tell_delivery.deliver(tell_delivery.by_id(conn, to), body, sender, wake_it=False)
    except ValueError as error:
        return f"{to}: {error}"

    return "" if delivery.will_read else f"{to}: {delivery.line}"


def _cmd(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        try:
            child = lemon.lemon_id(conn, args.child)
            new_parent = lemon.lemon_id(conn, args.to)
            try:
                sender = lemon.own_id(conn, args.channel or "")
            except LookupError:
                sender = "user"  # a person at a shell

            old_parent = links.parent_of(conn, child)
            links.set_parent(conn, child, new_parent)
            events.record(
                "lemon-parent", child, f"reparented from {old_parent or 'none'} to {new_parent}"
            )
            try:
                note = sync_file(conn, child, new_parent)
            except (ValueError, store.ChangedUnderneath, OSError):
                _restore(conn, child, old_parent)
                raise
        except (
            LookupError,
            ValueError,
            store.ChangedUnderneath,
            links.LinkError,
            OSError,
        ) as error:
            _fail(args, str(error))
            return

        was = f" from {old_parent}" if old_parent else ""
        unread = [
            line
            for line in (
                _tell(
                    conn,
                    child,
                    f"{sender} handed you{was} to a new parent, {new_parent}."
                    " Report to it from here on.",
                    sender,
                ),
                _tell(
                    conn,
                    new_parent,
                    f"{sender} handed {child} to you{was}."
                    " It is now your child, and your watchers and cleanup notes apply to it.",
                    sender,
                ),
            )
            if line
        ]

    if args.json:
        print(
            json.dumps(
                {
                    "lemon_id": child,
                    "parent": new_parent,
                    "was": old_parent,
                    "note": note,
                    "unread": unread,
                }
            )
        )
        return

    print(f"{child}: parent {old_parent or 'none'} -> {new_parent}")
    for line in (note, *unread):
        if line:
            print(line, file=sys.stderr)


def add_parser(brief_subparsers: argparse._SubParsersAction) -> None:
    parser = brief_subparsers.add_parser(
        "reparent",
        help="Hand a child to another lemon as its parent",
        description="Rewrite a child's parent link and its brief's `parent:`, and tell the child"
        " and the new parent. Use it for each child before a lead ends or hands itself back.",
    )
    parser.add_argument("child", help="The child: a Lemon-ID, channel, or brief name")
    parser.add_argument(
        "--to", required=True, help="The new parent: a Lemon-ID, channel, or brief name"
    )
    parser.add_argument("--channel", help="This lemon's channel, overriding self detection")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(func=_cmd)
