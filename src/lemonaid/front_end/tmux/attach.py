"""`lemonaid attach`: open tmux where you left it, first offering to restore lemons lost with it."""

import argparse
import fnmatch
import os
import shutil
import sys
from collections import abc

from ...inbox import db, ended, transcript
from ...restore import cli, loss
from . import command, follow, home, relink, scratch, server
from .bootstrap import changes

_NAMED = 5  # how many lost lemons the question names
_DESCRIPTION = """Opens tmux on the session you were last in. Use it when you closed the terminal, left
tmux, or restarted the computer.

If lemons stopped when tmux did, it says how many, asks before restoring them, then opens the
one heard from last. After a restart it also opens the inbox if it was following you, and sets
the key and mouse that `lemonaid bootstrap` set."""


def _heard(row: db.Notification) -> float:
    return max(row.created_at, row.turn_at or 0.0)


def _lost(running: bool) -> list[db.Notification]:
    """The lemons to offer, last heard from first. One a restore already failed to start is
    offered again only when tmux is gone, so it doesn't bring up the question every time."""
    with db.connect() as conn:
        loss.mark(conn, by="attach")
        rows = loss.restorable(loss.candidates(conn))
    gone = transcript.missing(rows)
    return sorted(
        (
            row
            for row in rows
            if row.switch_source == "tmux"
            and ended.lost(row.metadata)
            and row.channel not in gone
            and not home.elsewhere(row.metadata)
            and not (running and ended.failed(row.metadata))
        ),
        key=_heard,
        reverse=True,
    )


def _question(names: abc.Sequence[str]) -> str:
    count = "1 lemon" if len(names) == 1 else f"{len(names)} lemons"
    more = f" and {len(names) - _NAMED} more" if len(names) > _NAMED else ""
    return (
        f"{count} stopped when tmux did: {', '.join(names[:_NAMED])}{more}.\n"
        "Start again where they left off? [Y/n] "
    )


def _agreed(question: str) -> bool:
    try:
        return input(question).strip().lower() in ("", "y", "yes")
    except EOFError:
        print()
        return False


def _restore(channels: abc.Container[str]) -> None:
    cli.restore(
        argparse.Namespace(wait=0, json=False, auto=False, into_running=False, dry_run=False),
        only=channels,
    )


def _hidden(session: str) -> bool:
    return fnmatch.fnmatchcase(session, follow.INTERNAL_SESSION_GLOB)


def _lemon_window(channels: abc.Iterable[str]) -> str:
    """The window the first of *channels* whose lemon's own process runs on this server is in,
    as a tmux target, or ""."""
    with db.connect() as conn:
        rows = [db.get_by_channel(conn, channel, unread_only=False) for channel in channels]
        found = relink.survey(conn, [row for row in rows if row]) or []
    places = (
        each.location or each.row.metadata
        for each in found
        if each.state in (relink.OK, relink.RELINKED)
    )
    return next(
        (
            f"={place['tmux_session']}:{place['tmux_window']}"
            for place in places
            if not _hidden(place["tmux_session"])
        ),
        "",
    )


def _last_session() -> str:
    """The session a client was last in, as a tmux target, leaving out lemonaid's hidden ones."""
    listed = command.run(["list-sessions", "-F", "#{session_last_attached}\t#{session_name}"])
    sessions = [
        (int(at or 0), name)
        for at, _, name in (line.partition("\t") for line in listed.stdout.splitlines())
        if not _hidden(name)
    ]
    return f"={max(sessions)[1]}:" if sessions else ""


def _cmd(args: argparse.Namespace) -> None:
    if not shutil.which("tmux"):
        sys.exit("tmux is not installed. On macOS: brew install tmux")

    running = server.started(None) != server.GONE
    lost = _lost(running)
    restoring = bool(lost) and (
        args.yes or _agreed(_question([row.name or row.channel for row in lost]))
    )
    if not restoring and not running:
        sys.exit(
            "Nothing was started. Run `lemonaid attach` again when you want them."
            if lost
            else "tmux isn't running, and there is no lemon to restore."
            " `lemonaid bootstrap` starts your first two."
        )

    inside = bool(os.environ.get("TMUX"))
    offered = [row.channel for row in lost] if restoring else []
    if offered:
        _restore(offered)
    target = (_lemon_window(offered) if offered else "") or _last_session()
    if not target:
        sys.exit("No tmux session is open. `lemonaid restore --dry-run` lists any lost lemons.")

    changes.renew()
    if scratch.is_follow_enabled() and not scratch.marked_pane():
        command.run(["run-shell", "-t", target, "lemonaid tmux scratch --ensure"])
    if inside and not restoring:
        print("You're already in tmux.")
        return

    os.execvp("tmux", ["tmux", "switch-client" if inside else "attach-session", "-t", target])


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "attach",
        help="Get back into tmux after closing the terminal or restarting the computer",
        description=_DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--yes", action="store_true", help="restore lost lemons without asking")
    parser.set_defaults(func=_cmd)
