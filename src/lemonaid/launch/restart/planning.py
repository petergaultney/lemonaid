"""Read-only checks of the process and pane that a configured resume will replace."""

import dataclasses
import os
import shlex
import typing as ty
from pathlib import Path

from ...brief import identity, lemon
from ...config import Config
from ...harness.claude import launch_args
from ...harness.codex import daemon
from ...inbox import db
from ...messages import recipient
from ...restore import carried, launch
from ...watch import registry
from .. import command, hosted
from . import fresh, native, pane, process, state

PROMPT = (
    "You were just restarted in the same native session. Keep your existing task and brief. "
    "Rearm any watchers or other transient state you need to manage, read your pending mailbox "
    "messages, and continue your existing work."
)
# A read lemon stays read through the resume turn when `[inbox] auto_read` takes (quiet).
QUIET = " End your turn with (quiet) if nothing is waiting for the user."


def idle(row: db.Notification, force: bool) -> None:
    if not force and (row.asks or row.turn_at is not None):
        raise ValueError("The lemon is mid-turn or asking for input; use --force to interrupt it")


class Owned(ty.NamedTuple):
    pane: pane.Pane
    source: process.Identity  # the harness process a hook recorded
    root: process.Identity  # the pane's own process: the harness, or the shell that started it
    lineage: list[process.Identity]  # the harness and its ancestors


def owned(row: db.Notification) -> Owned:
    """The pane *row*'s harness runs in, and that harness, as a hook recorded them.

    Raises ValueError unless the recorded process still runs in that pane, the only
    harness in its ancestry up to the pane.
    """
    target_pane = pane.locate(
        str(row.metadata.get("tmux_socket") or ""), str(row.metadata.get("tty") or "")
    )
    if target_pane.dead or target_pane.cwd != row.metadata.get("cwd"):
        raise ValueError("The live pane and recorded directory disagree")
    native.refresh(row.channel)
    recorded = native.binding(row.channel)
    if not recorded or recorded["session_id"] != row.metadata.get("session_id"):
        raise ValueError(
            "No process binding for this native session; obtain a fresh hook observation"
        )
    source = process.Identity(**recorded["identity"])
    root = process.inspect(target_pane.pid)
    lineage = process.ancestry(source.pid)
    if (
        root is None
        or root not in lineage
        or not process.same(source)
        or source.tty != target_pane.tty.removeprefix("/dev/")
    ):
        raise ValueError("The native process no longer owns the recorded pane")
    if sum(recipient.is_harness(p.executable) for p in lineage[: lineage.index(root) + 1]) != 1:
        raise ValueError("Multiple harnesses share the terminal ancestry")

    return Owned(target_pane, source, root, lineage)


def _flags(harness: str, argv: list[str], onto_daemon: bool) -> list[str]:
    """The live process's flags the resume keeps, and with *onto_daemon*, the shared
    daemon's address, which Codex's default `--remote unix://` names."""
    kept = carried.flags(harness, argv)
    if not onto_daemon:
        return kept

    if harness != "codex":
        raise ValueError("Only a Codex lemon can be moved onto Codex's shared daemon")
    if "--remote" in kept:
        raise ValueError("The lemon already runs on Codex's shared daemon")

    return [*kept, "--remote", daemon.SCHEME]


class _Subject(ty.NamedTuple):
    channel: str
    brief: Path | None
    row: db.Notification | None


def _subject(conn, target: str, fresh_thread: bool) -> _Subject:
    """The attached lemon *target* names, or with *fresh_thread*, the lemon on channel *target*
    even when it has no brief."""
    try:
        attached = lemon.attachment(conn, target, claim_pending=False)
    except LookupError:
        if not fresh_thread:
            raise

        return _Subject(target, None, db.get_by_channel(conn, target, unread_only=False))

    return _Subject(attached.channel, attached.path, attached.notification)


def build(
    conn,
    target: str,
    config: Config,
    force: bool = False,
    onto_daemon: bool = False,
    interactive: bool = False,
    fresh_thread: bool = False,
) -> dict:
    subject = _subject(conn, target, fresh_thread)
    row = subject.row
    if row is None or row.is_archived:
        raise ValueError(
            state.inspection(subject.channel) or "The lemon has no live row; use lemon resume"
        )
    harness = row.channel.partition(":")[0]
    if harness not in ("claude", "codex"):
        raise ValueError("Restart supports Claude and Codex sessions")
    if fresh_thread and harness != "codex":
        raise ValueError("A fresh restart supports Codex lemons only")
    if fresh_thread and onto_daemon:
        raise ValueError("--fresh starts a new thread, so it cannot also join the shared daemon")
    idle(row, force)
    target_pane, source, root, lineage = owned(row)
    argv = launch_args.argv(source.pid)
    if reason := command.unclaimable(shlex.join(argv)):
        raise ValueError(reason)
    if fresh_thread:
        line, environment = fresh.line(
            argv, Path(target_pane.cwd), fresh.prompt(subject.brief), config
        )
        cwd = target_pane.cwd
    else:
        planned = launch.launch(
            row,
            config,
            PROMPT + (QUIET if row.is_read else ""),
            dedicated=True,
            flags=_flags(harness, argv, onto_daemon),
        )
        if planned is None or not planned.prompted or planned.cwd != target_pane.cwd:
            raise ValueError(
                "The configured resume command cannot resume here with restart instructions"
            )
        if onto_daemon:
            hosted.require_trust(planned.line, Path(planned.cwd), interactive)
        line, environment, cwd = planned.line, planned.environment, planned.cwd
    caller = process.ancestry(os.getpid())
    own_chain = caller[: caller.index(source)] if source in caller else []
    waiters = registry.mine(row.channel)
    allowed = {p.pid for p in lineage + own_chain} | {w.pid for w in waiters}
    # Children may be native helpers or tools: do not infer their purpose or signal them.
    # The harness owns their shutdown; all must leave the TTY before pane replacement.
    descendants = process.descendants(source.pid)
    if any(p.pid not in allowed and p not in descendants for p in process.on_tty(target_pane.tty)):
        raise ValueError("Unrelated jobs share the terminal")
    return {
        "channel": row.channel,
        "lemon_id": identity.from_path(subject.brief) if subject.brief else "",
        "brief": str(subject.brief or ""),
        "pane": dataclasses.asdict(target_pane),
        "source": dataclasses.asdict(source),
        "root": dataclasses.asdict(root),
        "line": line,
        "environment": environment,
        "cwd": cwd,
        "force": force,
        "onto_daemon": onto_daemon,
        "interactive": interactive,
        "fresh": fresh_thread,
        "exit_option": pane.exit_option(target_pane),
    }
