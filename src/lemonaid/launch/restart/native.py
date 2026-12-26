"""Record process ownership from ordinary hooks, without inspecting native settings."""

import dataclasses
import os
import subprocess

from ...harness import programs
from ...harness.claude import launch_args
from ...harness.program import Program
from ...inbox import db
from ...log import get_logger
from . import process, state


def _record(channel: str, session: str, source: process.Identity) -> None:
    state.write(
        "native-" + state.key(channel) + ".json",
        {
            "session_id": session,
            "identity": dataclasses.asdict(source),
            "argv": launch_args.argv(source.pid),  # what restore carries over (`restore.carried`)
        },
    )


def _showing(program: Program, session: str) -> process.Identity | None:
    pid = program.showing(session) if program.showing else None
    return None if pid is None else process.inspect(pid)


def _observe(data: dict, harness: str) -> None:
    session = data.get("session_id") or data.get("thread_id") or data.get("thread-id")
    if not isinstance(session, str) or not session:
        return
    ancestors = process.ancestry(os.getppid())
    source = next((entry for entry in ancestors if programs.is_harness(entry.executable)), None)
    program = programs.named(harness)
    if source is None or not program.runs(source.executable):
        return
    if program.is_shared_server(launch_args.argv(source.pid)):
        source = _showing(program, session)
        if source is None:
            return
    _record(program.channel(session), session, source)


def binding(channel: str) -> dict | None:
    return state.read("native-" + state.key(channel) + ".json")


def refresh(channel: str) -> bool:
    """Record the terminal now showing *channel*'s session, if a hook hasn't; whether one does.

    A terminal joining a session its harness's shared server already runs fires no hook to
    say so, but its command line resumes the session, which names it.
    """
    program = programs.of(channel)
    session = channel.partition(":")[2]
    source = _showing(program, session)
    if source is None:
        return False

    if (binding(channel) or {}).get("identity") != dataclasses.asdict(source):
        _record(channel, session, source)
    return True


def recorded_argv(channel: str) -> list[str]:
    """The argv *channel*'s harness was last seen started with, [] when none was recorded."""
    found = (binding(channel) or {}).get("argv")
    return [str(arg) for arg in found] if isinstance(found, list) else []


def recovery_required(channel: str) -> bool:
    operation = state.latest(channel)
    if not operation or operation["phase"] != "partial":
        return False
    current = binding(channel)
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    return (
        not current
        or row is None
        or row.metadata.get("tty") != "/dev/" + current["identity"]["tty"]
        or current["identity"] == operation["plan"]["source"]
        or not process.same(process.Identity(**current["identity"]))
    )


def observe(data: dict, harness: str) -> None:
    try:
        _observe(data, harness)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        get_logger("restart.native").debug("Cannot record process ownership: %s", error)


def replacement(channel: str, original: dict) -> process.Identity | None:
    """The live process a hook recorded for *channel* since *original*, if any."""
    current = binding(channel)
    if not current or current["identity"] == original:
        return None
    source = process.Identity(**current["identity"])
    return source if process.same(source) else None


def replaced(channel: str, original: dict) -> process.Identity | None:
    """`replacement`, or the terminal showing the session when it has run no hook."""
    found = replacement(channel, original)
    if found is None and refresh(channel):
        return replacement(channel, original)

    return found


def resumed(channel: str, original: dict, root_pid: int) -> bool:
    source = replaced(channel, original)
    return source is not None and any(p.pid == root_pid for p in process.ancestry(source.pid))
