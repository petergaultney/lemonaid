"""Direct links to a lemon's recorded tmux pane or cmux surface."""

import argparse
import os
import re
import sqlite3
import subprocess
import sys
from collections import abc
from urllib.parse import quote, unquote, urlsplit

from .brief import lemon, store
from .front_end import cmux, pick
from .front_end.cmux import adapter
from .front_end.tmux import clients, jump_target, navigation, server
from .inbox import db, ended
from .log import get_logger
from .restore import asked

_log = get_logger("go")


def _lost(channel: str) -> str:
    return (
        "lost with its tmux server; lemonaid restore brings it back,"
        f" lemonaid restore dismiss {channel} clears it"
    )


def _target(value: str) -> str:
    if "://" in value:
        url = urlsplit(value)
        if url.scheme != "lemonaid" or url.netloc != "go" or url.query or url.fragment:
            raise ValueError("Expected lemonaid://go/<Lemon-ID-or-channel>")

        value = unquote(url.path.removeprefix("/"))
    if not value or re.search(r"[\s/\x00-\x1f\x7f]", value):
        raise ValueError("Expected a Lemon-ID or channel")

    return value


def _notification(conn: sqlite3.Connection, target: str) -> db.Notification:
    found = db.get_by_channel(conn, target, unread_only=False)
    if found is None:
        found = lemon.attachment(conn, target).notification
    if found is None or found.status == "archived":
        raise LookupError(f"No active lemon for {target!r}")

    return found


def _tmux(command: list[str], *args: str) -> str:
    result = subprocess.run(
        [*command, *args], capture_output=True, text=True, check=True, timeout=5
    )
    return result.stdout.strip()


def _pane(command: list[str], found: db.Notification) -> str:
    if told := asked.ask(found.channel, found.metadata, found.name or ""):
        raise LookupError(told)

    jump_target.require_identity(found.metadata)
    if "tmux_server_pid" in found.metadata:
        jump_target.require_server(found.metadata, _tmux(command, *jump_target.SERVER_PID))
    return jump_target.resolve(found.metadata, _tmux(command, *jump_target.QUERY))


def jump_problems(rows: abc.Iterable[db.Notification]) -> dict[str, str]:
    panes: dict[str, str] = {}
    pids: dict[str, str] = {}
    failures: dict[str, str] = {}
    problems: dict[str, str] = {}
    for row in rows:
        if row.switch_source != "tmux":
            continue

        if ended.lost(row.metadata):
            problems[row.channel] = _lost(row.channel)
            continue

        try:
            jump_target.require_identity(row.metadata)
        except LookupError as error:
            problems[row.channel] = str(error)
            continue

        socket = row.metadata.get("tmux_socket") or ""
        if socket not in panes and socket not in failures:
            try:
                panes[socket] = _tmux(navigation.server_args(socket), *jump_target.QUERY)
            except (OSError, subprocess.SubprocessError) as error:
                gone = isinstance(error, subprocess.CalledProcessError) and server.gone(
                    error.stderr or ""
                )
                failures[socket] = "" if gone else "Cannot check the recorded tmux server"
                _log.warning("could not check grove jump targets: %s", error)
        if socket in failures:
            problems[row.channel] = failures[socket] or _lost(row.channel)
            continue

        try:
            if "tmux_server_pid" in row.metadata:
                if socket not in pids:
                    pids[socket] = _tmux(navigation.server_args(socket), *jump_target.SERVER_PID)
                jump_target.require_server(row.metadata, pids[socket])
            jump_target.resolve(row.metadata, panes[socket])
        except LookupError as error:
            problems[row.channel] = str(error)
        except (OSError, subprocess.SubprocessError) as error:
            problems[row.channel] = "Cannot check the recorded tmux server"
            _log.warning("could not check grove jump targets: %s", error)
    return problems


def _client(command: list[str], explicit: str, source_pane: str) -> str:
    try:
        return clients.choose(lambda *args: _tmux(command, *args), explicit, source_pane)
    except LookupError as error:
        if explicit:
            raise
        raise LookupError(f"{error}. Use --client NAME") from error


def jump_tmux(found: db.Notification, client: str) -> None:
    """Switch tmux client *client* to the pane *found* runs in, as `lemonaid go --client` does.

    Raises LookupError when the pane is gone or ambiguous, or the client isn't attached.
    """
    command = navigation.server_args(found.metadata.get("tmux_socket"))
    _tmux(command, "switch-client", "-c", _client(command, client, ""), "-t", _pane(command, found))


def _jump_cmux(found: db.Notification) -> None:
    """Focus the surface the inbox would switch to, but never resume a lemon that has none."""
    try:
        surface = adapter.locate(found.metadata)
    except cmux.navigation.CmuxUnavailable as error:
        raise LookupError("cmux did not answer; no jump made") from error

    if surface is None:
        raise LookupError("The lemon has no cmux surface; resume it from the inbox")
    if surface == cmux.navigation.AMBIGUOUS:
        raise LookupError("Several cmux surfaces run this lemon; no jump made")
    if surface == cmux.navigation.UNKNOWN:
        raise LookupError("Could not tell which cmux surface runs this lemon; no jump made")
    if not cmux.navigation.switch_to_surface(surface):
        raise LookupError("cmux did not focus the lemon's surface")


def _focus(instance: str, pane: str) -> None:
    front_end = pick.around_caller()
    if front_end is None or front_end.focus is None:
        raise ValueError("--pane needs a tmux or WezTerm pane to run in")
    if refused := front_end.focus(instance, pane):
        raise LookupError(f"not brought forward: {refused}")


def _cmd_go(args: argparse.Namespace) -> None:
    try:
        if args.pane:
            if args.target or args.link or args.client:
                raise ValueError("--pane takes no lemon, --link or --client")
            _focus(args.instance, args.pane)
            return

        target = _target(args.target)
        if args.link:
            url = f"lemonaid://go/{quote(target, safe='')}"
            print(f"\x1b]8;;{url}\x1b\\{target}\x1b]8;;\x1b\\")
            return

        with db.connect() as conn:
            found = _notification(conn, target)
        if found.switch_source == "cmux":
            if args.client:
                raise ValueError("--client names a tmux client; this lemon runs in cmux")
            _jump_cmux(found)
            return
        if found.switch_source != "tmux":
            raise ValueError("lemonaid go supports tmux and cmux lemons only")

        socket = found.metadata.get("tmux_socket")
        command = navigation.server_args(socket)
        own_socket = os.environ.get("TMUX", "").split(",", 1)[0]
        source_pane = os.environ.get("TMUX_PANE", "") if not socket or socket == own_socket else ""
        pane = _pane(command, found)
        client = _client(command, args.client, source_pane)
        _tmux(command, "switch-client", "-c", client, "-t", pane)
    except (
        LookupError,
        ValueError,
        OSError,
        subprocess.SubprocessError,
        store.ChangedUnderneath,
    ) as error:
        print(f"lemonaid go: {error}", file=sys.stderr)
        raise SystemExit(1) from error


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("go", help="Jump to a lemon by Lemon-ID, channel, or link")
    parser.add_argument(
        "target", nargs="?", default="", help="Lemon-ID, channel, or lemonaid://go/... URL"
    )
    parser.add_argument(
        "--client", default="", help="Exact attached tmux client name (usually /dev/ttysNNN)"
    )
    parser.add_argument(
        "--link", action="store_true", help="Print an OSC 8 link instead of jumping"
    )
    parser.add_argument(
        "--pane",
        default="",
        help="Instead of a lemon, bring this tmux or WezTerm pane forward in your own terminal",
    )
    parser.add_argument(
        "--instance",
        default="",
        help="With --pane, the socket of the tmux server or WezTerm instance the pane is on;"
        " it must be your own, since a pane ID means nothing on another",
    )
    parser.set_defaults(func=_cmd_go)
