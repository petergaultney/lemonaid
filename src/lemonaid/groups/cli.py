"""`lemonaid group`: name a set of lemons so the inbox can keep them together."""

import argparse
import dataclasses
import json
import sqlite3
import sys

from .. import brief, lineage
from ..inbox import db
from . import color, move_cli, placing, store, sync


def _fail(args: argparse.Namespace, error: str) -> None:
    if args.json:
        print(json.dumps({"error": error}))
    else:
        print(error, file=sys.stderr)
    raise SystemExit(1)


def _named(conn: sqlite3.Connection, args: argparse.Namespace, name: str) -> str:
    """The Lemon-ID *name* means, or the channel of a session with no brief; `self` is the caller."""
    try:
        if name == "self":
            return brief.lemon.own_id(conn, args.channel or "")

        return brief.lemon.lemon_id(conn, name)
    except (LookupError, ValueError, brief.store.ChangedUnderneath) as error:
        if db.get_by_channel(conn, name, unread_only=False):
            return name  # a session with no brief is grouped by its channel

        _fail(args, str(error))
        raise


def _lemons(conn: sqlite3.Connection, args: argparse.Namespace) -> list[str]:
    """The Lemon-IDs the arguments name, with every descendant of each under --tree."""
    named = [_named(conn, args, name) for name in args.lemons]
    if not args.tree:
        return named

    return list(
        dict.fromkeys(
            lemon_id
            for root in named
            for lemon_id in (root, *lineage.links.descendants(conn, root))
        )
    )


def _group(conn: sqlite3.Connection, args: argparse.Namespace, name: str) -> store.Group:
    try:
        return store.find(conn, name)
    except (LookupError, store.GroupError) as error:
        _fail(args, str(error))
        raise


def _as_json(conn: sqlite3.Connection, group: store.Group) -> dict:
    return {
        "name": group.name,
        "position": group.position,
        "color": group.saved_color,
        "members": [
            dataclasses.asdict(lineage.describe.describe(conn, lemon_id))
            for lemon_id in group.members
        ],
    }


def _print_group(conn: sqlite3.Connection, group: store.Group) -> None:
    print(group.name)
    for lemon in (lineage.describe.describe(conn, m) for m in group.members):
        print("\t" + "\t".join((lemon.lemon_id, lemon.status or "-", lemon.channel or "-")))


def _report(
    conn: sqlite3.Connection,
    args: argparse.Namespace,
    group: store.Group,
    unwritten: list[str],
    left: dict[str, list[str]] | None = None,
    **changed: list[str],
) -> None:
    """Print *group*, and any brief whose `Groups:` line couldn't be rewritten."""
    if args.json:
        print(
            json.dumps(
                {
                    "group": _as_json(conn, group),
                    **changed,
                    **({} if left is None else {"left": left}),
                    "unwritten": unwritten,
                    "error": None,
                }
            )
        )
        return

    _print_group(conn, group)
    for lemon_id, names in (left or {}).items():
        print(f"{lemon_id} left {', '.join(names)}", file=sys.stderr)
    for path in unwritten:
        print(f"Couldn't update the Groups: line in {path}", file=sys.stderr)


def _cmd_list(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        if args.use_self or args.lemon:
            groups = store.groups_of(
                conn, _named(conn, args, "self" if args.use_self else args.lemon)
            )
        else:
            groups = [group for group in store.all_groups(conn) if group.members]

        if args.json:
            print(json.dumps({"groups": [_as_json(conn, g) for g in groups], "error": None}))
            return

        for group in groups:
            _print_group(conn, group)


def _place(
    args: argparse.Namespace, lemons: list[str], conn: sqlite3.Connection, *, move: bool, make: bool
) -> None:
    try:
        if move:
            placed = placing.join(conn, args.name, lemons, make=make)
        else:
            placed = placing.add(conn, args.name, lemons, also=args.also)
    except (LookupError, store.GroupError) as error:
        _fail(args, str(error))
        raise

    _report(
        conn,
        args,
        placed.group,
        sync.write_lines(conn, lemons),  # every named lemon, so a retry repairs a failed write
        added=placed.added,
        left=placed.left if move else None,
    )


def _cmd_create(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        _place(args, _lemons(conn, args), conn, move=True, make=True)


def _cmd_join(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        _place(args, _lemons(conn, args), conn, move=True, make=False)


def _cmd_add(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        _place(args, _lemons(conn, args), conn, move=False, make=False)


def _cmd_remove(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        group = _group(conn, args, args.name)
        removed = store.remove(conn, group, _lemons(conn, args))
        _report(
            conn,
            args,
            store.find(conn, group.name),
            sync.write_lines(conn, removed),
            removed=removed,
        )


def _cmd_rename(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        try:
            group = store.rename(conn, _group(conn, args, args.name), args.new_name)
        except store.GroupError as error:
            _fail(args, str(error))
            raise

        _report(conn, args, group, sync.write_lines(conn, group.members))


def _cmd_color(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        try:
            group = color.save(conn, _group(conn, args, args.name), color.parsed(args.color or ""))
        except store.GroupError as error:
            _fail(args, str(error))
            raise

        if args.json:
            print(json.dumps({"group": _as_json(conn, group), "error": None}))
            return

    print(f"{group.name}\t{group.saved_color or 'no saved color'}")


def _cmd_delete(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        group = _group(conn, args, args.name)
        store.delete(conn, group)
        unwritten = sync.write_lines(conn, group.members)

    if args.json:
        print(json.dumps({"deleted": group.name, "unwritten": unwritten, "error": None}))
        return

    print(f"Deleted {group.name}")
    for path in unwritten:
        print(f"Couldn't update the Groups: line in {path}", file=sys.stderr)


def _cmd_sync(args: argparse.Namespace) -> None:
    """Set each lemon's groups from its brief's line; one with no line is skipped."""
    with db.connect() as conn:
        read = {lemon_id: sync.read_line(conn, lemon_id) for lemon_id in _lemons(conn, args)}

    if args.json:
        lemons = [
            {"lemon_id": k, "groups": list(v) if v is not None else None} for k, v in read.items()
        ]
        print(json.dumps({"lemons": lemons, "error": None}))
        return

    for lemon_id, names in read.items():
        shown = "no Groups: line; left as it was" if names is None else ", ".join(names) or "-"
        print("\t".join((lemon_id, shown)))


def _common(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument("--channel", help="This lemon's channel, overriding self detection")
    parser.add_argument("--json", action="store_true", help="Print the result as JSON")
    return parser


def _members(parser: argparse.ArgumentParser, nargs: str) -> None:
    parser.add_argument(
        "lemons",
        nargs=nargs,
        metavar="LEMON",
        help="A Lemon-ID, channel, brief name or path (attached or not), or `self`",
    )
    parser.add_argument(
        "--tree", action="store_true", help="Each LEMON's children, their children, and so on too"
    )


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "group",
        help="Named groups of lemons, kept together in the inbox",
        description="A group is a name and a set of lemons, recorded by Lemon-ID "
        "so membership survives resumes and renamed briefs, and each member "
        "brief's Groups: line carries it to another machine. `join` moves a lemon "
        "into a group and out of its others; `add --also` keeps both. See docs/groups.md.",
    )
    group_subparsers = parser.add_subparsers(dest="group_command", required=True)

    listing = _common(group_subparsers.add_parser("list", help="Every group and its members"))
    target = listing.add_mutually_exclusive_group()
    target.add_argument(
        "--self", dest="use_self", action="store_true", help="Only the groups I belong to"
    )
    target.add_argument("--lemon", help="Only the groups this lemon belongs to")
    listing.set_defaults(func=_cmd_list)

    create = _common(group_subparsers.add_parser("create", help="Make a group, with members"))
    create.add_argument("name")
    _members(create, "*")
    create.set_defaults(func=_cmd_create)

    join = _common(
        group_subparsers.add_parser(
            "join", help="Move lemons into an existing group, out of their others"
        )
    )
    join.add_argument("name")
    _members(join, "+")
    join.set_defaults(func=_cmd_join)

    add = _common(
        group_subparsers.add_parser(
            "add", help="Put lemons in a second group, keeping their others (needs --also)"
        )
    )
    add.add_argument("name")
    _members(add, "+")
    add.add_argument(
        "--also",
        action="store_true",
        help="Confirm that a lemon already in another group should be in both",
    )
    add.set_defaults(func=_cmd_add)

    remove = _common(group_subparsers.add_parser("remove", help="Take lemons out of a group"))
    remove.add_argument("name")
    _members(remove, "+")
    remove.set_defaults(func=_cmd_remove)

    rename = _common(group_subparsers.add_parser("rename", help="Give a group a new name"))
    rename.add_argument("name")
    rename.add_argument("new_name")
    rename.set_defaults(func=_cmd_rename)

    recolor = _common(
        group_subparsers.add_parser(
            "color",
            help="Save the color a group is drawn in, shown at once",
            description="Saves the group's color in the database. It outranks "
            "[tui.group_colors] in the config, which outranks the automatic one.",
        )
    )
    recolor.add_argument("name")
    choice = recolor.add_mutually_exclusive_group(required=True)
    choice.add_argument(
        "color", nargs="?", help="#rrggbb, #rgb, rgb(r, g, b) or a CSS name like teal"
    )
    choice.add_argument(
        "--clear",
        action="store_const",
        const="",
        dest="color",
        help="Forget the saved color",
    )
    recolor.set_defaults(func=_cmd_color)

    delete = _common(
        group_subparsers.add_parser("delete", help="Remove a group; its lemons are untouched")
    )
    delete.add_argument("name")
    delete.set_defaults(func=_cmd_delete)

    move_cli.setup_parser(group_subparsers)

    sync_parser = _common(
        group_subparsers.add_parser(
            "sync", help="Set lemons' groups from their briefs' Groups: lines"
        )
    )
    _members(sync_parser, "+")
    sync_parser.set_defaults(func=_cmd_sync)
