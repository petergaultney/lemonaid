"""What finding a harness's processes, and the sessions they run, takes of it."""

import dataclasses
from collections import abc

from ..inbox import db


def recorded_session(row: db.Notification, known: abc.Iterable[str]) -> str:
    """The session ID *row* records, or the one of *known* its shortened channel names."""
    if session_id := row.metadata.get("session_id"):
        return session_id

    prefix = row.channel.partition(":")[2]
    matches = [each for each in known if each.startswith(prefix)] if prefix else []
    return matches[0] if len(matches) == 1 else row.channel


def _no_ttys() -> dict[str, set[str]] | None:
    return {}


@dataclasses.dataclass(frozen=True)
class Program:
    name: str
    channel: abc.Callable[[str | None], str]
    """The inbox channel of a whole session ID. Raises `UnidentifiedSession` without one."""
    session_variable: str = ""
    """Names the session to every command run in it."""
    runs: abc.Callable[[str], bool] = lambda executable: False
    """Whether an executable is the harness itself."""
    runs_commands: abc.Callable[[str], bool] = lambda executable: False
    """Whether an executable is the harness, or a helper it runs a session's commands from."""
    keeps_starters_environment: bool = False
    """Its sessions run on a shared server, so a command's environment can also name the session,
    of any harness, that happened to start the server."""
    ttys: abc.Callable[[], dict[str, set[str]] | None] = _no_ttys
    """The ttys each running session is on, by session ID, or None if `ps` couldn't say."""
    session: abc.Callable[[db.Notification, abc.Iterable[str]], str] = recorded_session
    """A row's session, as the IDs from `ttys` name it."""
    holds: abc.Callable[[str, str], bool | None] | None = None
    """Whether the process of (session, tty) has that terminal's foreground now, None if `ps`
    couldn't say. A harness without this can't be asked cheaply."""
    is_shared_server: abc.Callable[[list[str]], bool] = lambda argv: False
    on_shared_server: abc.Callable[[str], bool] = lambda tty: False
    """Whether the harness on a tty runs its session on the shared server, or can't be told not to."""
    showing: abc.Callable[[str], int | None] | None = None
    """The pid of the terminal process showing a session that the shared server runs."""
    started: abc.Callable[[str], bool] = lambda session: False
    """Whether a session with no inbox row is one that has started, rather than a wrong ID."""
