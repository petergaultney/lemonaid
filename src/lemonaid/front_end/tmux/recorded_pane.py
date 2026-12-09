"""Resolve saved tmux locations without following a reused tty."""

import subprocess
import typing as ty
from collections import abc

from ...log import get_logger
from . import jump_target, navigation, server

_log = get_logger("front_end.tmux.recorded_pane")


def has_identity(metadata: dict[str, ty.Any]) -> bool:
    return any(
        metadata.get(key) for key in ("tmux_session", "tmux_session_order", "tmux_pane_identity")
    )


def locate(metadata: dict[str, ty.Any]) -> tuple[str | None, str | None]:
    socket = metadata.get("tmux_socket")
    if socket and socket != navigation.current_socket():
        raise navigation.TmuxUnavailable("Recorded tmux server is not the current server")

    tty = metadata.get("tty")
    if not tty and not metadata.get("tmux_pane_identity"):
        return None, None

    if not has_identity(metadata):
        return navigation.get_pane_for_tty(tty)

    try:
        if "tmux_server_pid" in metadata:
            jump_target.require_server(
                metadata,
                subprocess.run(
                    [*navigation.server_args(socket), *jump_target.SERVER_PID],
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=2,
                ).stdout,
            )
        result = subprocess.run(
            [
                *navigation.server_args(socket),
                "list-panes",
                "-a",
                "-F",
                "#{pane_id}|#{pane_tty}|#{session_name}|#{session_created}|#{start_time}|#{session_id}",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise navigation.TmuxUnavailable(str(error)) from error
    except LookupError:
        return None, None

    matches: set[tuple[str, str]] = set()
    for line in result.stdout.splitlines():
        parts = line.split("|")
        if len(parts) != 6 or (tty and parts[1] != tty):
            continue

        pane, _, session, created, started, session_id = parts
        try:
            order = [int(created), int(started), int(session_id.removeprefix("$"))]
        except ValueError:
            continue

        # The recorded order holds tmux's session id, which a rename keeps.
        if (
            metadata.get("tmux_session")
            and not metadata.get("tmux_session_order")
            and metadata["tmux_session"] != session
        ):
            continue

        if metadata.get("tmux_session_order") and metadata["tmux_session_order"] != order:
            continue

        if metadata.get("tmux_pane_identity") and metadata["tmux_pane_identity"] != [
            pane,
            order[1],
        ]:
            continue

        matches.add((session, pane))

    return next(iter(matches)) if len(matches) == 1 else (None, None)


def pane_metadata() -> dict[str, list[dict[str, ty.Any]]]:
    """Live physical panes by TTY; linked aliases use the first sorted location."""
    socket = navigation.current_socket()
    try:
        result = subprocess.run(
            [
                *navigation.server_args(socket),
                "list-panes",
                "-a",
                "-F",
                "#{pane_id}|#{pane_tty}|#{session_name}|#{window_index}|#{session_created}|#{start_time}|#{session_id}",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=0.5,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise navigation.TmuxUnavailable(str(error)) from error
    locations: dict[str, list[dict[str, ty.Any]]] = {}
    seen: set[tuple[str, int]] = set()
    for line in sorted(result.stdout.splitlines()):
        parts = line.split("|")
        if len(parts) != 7:
            continue
        pane, tty, session, window, created, started, sid = parts
        try:
            order = [int(created), int(started), int(sid.removeprefix("$"))]
        except ValueError:
            continue
        identity = (pane, order[1])
        if identity in seen:
            continue
        seen.add(identity)
        location = {
            "tty": tty,
            "tmux_session": session,
            "tmux_window": window,
            "tmux_pane_identity": [pane, order[1]],
            "tmux_session_order": order,
            **({"tmux_socket": socket} if socket else {}),
        }
        locations.setdefault(tty, []).append(location)
    return locations


class _Server(ty.NamedTuple):
    pid: str  # "" when no server runs on the socket
    panes: str  # `jump_target.QUERY`'s listing


def _server(socket: str) -> _Server | None:
    """The server on *socket* and its panes, or None when tmux can't say."""
    try:
        lines = subprocess.run(
            [
                *navigation.server_args(socket or None),
                *jump_target.SERVER_PID,
                ";",
                *jump_target.QUERY,
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        ).stdout.split("\n", 1)
    except subprocess.CalledProcessError as error:
        if server.gone(error.stderr or ""):
            return _Server("", "")

        _log.warning("could not list tmux panes on %r: %s", socket, error)
        return None
    except (OSError, subprocess.SubprocessError) as error:
        _log.warning("could not list tmux panes on %r: %s", socket, error)
        return None

    return _Server(lines[0].strip(), lines[1] if len(lines) > 1 else "")


def closed(rows: abc.Sequence[dict[str, ty.Any]]) -> list[bool | None]:
    """Whether each row's recorded pane is gone; None when tmux can't say."""
    servers: dict[str, _Server | None] = {}

    def judge(metadata: dict[str, ty.Any]) -> bool | None:
        socket = metadata.get("tmux_socket") or ""
        if socket not in servers:
            servers[socket] = _server(socket)
        found = servers[socket]
        if found is None:
            return None

        try:
            jump_target.require_server(metadata, found.pid)
            jump_target.resolve(metadata, found.panes)
        except LookupError:
            return True
        return False

    return [judge(metadata) for metadata in rows]
