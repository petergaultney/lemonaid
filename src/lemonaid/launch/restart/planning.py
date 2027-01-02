"""Read-only checks of the process and pane that a configured resume will replace."""

import dataclasses
import os
import shlex
import typing as ty
from pathlib import Path

from ... import dev_sandbox
from ...brief import identity, lemon
from ...config import Config
from ...harness import launch_args, programs, resume_lines
from ...harness.resume_line import ResumeLine
from ...inbox import db
from ...restore import carried, launch
from ...watch import registry
from .. import harness_launches
from ..harness_launch import SharedServer
from . import native, pane, process, state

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


def in_reach(source: process.Identity) -> None:
    """Raises ValueError when *source* runs outside the sandbox this command runs in."""
    if why := dev_sandbox.refusal((source.pid,)):
        raise ValueError(f"Its harness, pid {source.pid}, can't be stopped: {why}")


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
    if target_pane.dead:
        raise ValueError(f"The recorded pane {target_pane.pane} is dead")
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
    if sum(programs.is_harness(p.executable) for p in lineage[: lineage.index(root) + 1]) != 1:
        raise ValueError("Multiple harnesses share the terminal ancestry")

    return Owned(target_pane, source, root, lineage)


def _flags(
    harness: ResumeLine, server: SharedServer | None, argv: list[str], onto_daemon: bool
) -> list[str]:
    """The live process's flags the resume keeps, and with *onto_daemon*, its harness's
    shared *server*, at its default address."""
    kept = carried.flags(harness, argv)
    if not onto_daemon:
        return kept

    if server is None:
        raise ValueError("Only a Codex lemon can be moved onto Codex's shared daemon")
    if harness.server_flag in kept:
        raise ValueError("The lemon already runs on Codex's shared daemon")

    return [*kept, harness.server_flag, server.default_address]


def build(
    conn,
    target: str,
    config: Config,
    force: bool = False,
    onto_daemon: bool = False,
    interactive: bool = False,
) -> dict:
    attached = lemon.attachment(conn, target, claim_pending=False)
    row = attached.notification
    if row is None or row.is_archived:
        raise ValueError(
            state.inspection(attached.channel) or "The lemon has no live row; use lemon resume"
        )
    harness = resume_lines.of(row.channel)
    if not harness.takes_prompt:
        raise ValueError("Restart supports Claude and Codex sessions")
    idle(row, force)
    target_pane, source, root, lineage = owned(row)
    in_reach(source)
    argv = launch_args.argv(source.pid)
    if reason := harness_launches.unclaimable(shlex.join(argv)):
        raise ValueError(reason)
    server = harness_launches.of(row.channel).server
    planned = launch.launch(
        row,
        config,
        PROMPT + (QUIET if row.is_read else ""),
        dedicated=True,
        flags=_flags(harness, server, argv, onto_daemon),
    )
    if planned is None or not planned.prompted or planned.cwd != row.metadata["cwd"]:
        raise ValueError(
            "The configured resume command cannot resume here with restart instructions"
        )
    if onto_daemon and server:
        server.require_trust(planned.line, Path(planned.cwd), interactive)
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
        "lemon_id": identity.from_path(attached.path),
        "pane": dataclasses.asdict(target_pane),
        "source": dataclasses.asdict(source),
        "root": dataclasses.asdict(root),
        "line": planned.line,
        "environment": planned.environment,
        "cwd": planned.cwd,
        "force": force,
        "onto_daemon": onto_daemon,
        "interactive": interactive,
        "exit_option": pane.exit_option(target_pane),
    }
