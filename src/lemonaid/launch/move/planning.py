"""Read-only checks before a move: the process to stop, and the resume its front end will run."""

import dataclasses
import shlex
from pathlib import Path

from ... import dev_sandbox
from ...brief import identity, lemon
from ...config import Config
from ...front_end import location, pick
from ...harness import launch_args, resume_lines
from ...inbox import db
from ...restore import carried, launch
from ...resume import build_resume_command
from .. import harness_launches
from ..restart import native, process, state
from ..restart.planning import idle, in_reach
from .destination import Destination

PROMPT = (
    "You were just moved to {directory} and resumed in the same native session there. "
    "Keep your existing task and brief; your working directory is now {directory}. "
    "Rearm any watchers or other transient state you need to manage, read your pending "
    "mailbox messages, and continue your existing work."
)


def _location_patch(destination: Destination, workspace_key: str) -> dict[str, str]:
    """The recorded location a lemon has once it is at *destination*."""
    return {
        "cwd": destination.directory,
        **({workspace_key: destination.workspace} if workspace_key else {}),
    }


def moved(row: db.Notification, patch: dict[str, str]) -> db.Notification:
    return dataclasses.replace(row, metadata={**row.metadata, **patch})


def build(
    conn,
    target: str,
    destination: Destination,
    config: Config,
    force: bool = False,
    interactive: bool = False,
) -> dict:
    attached = lemon.attachment(conn, target, claim_pending=False)
    row = attached.notification
    if row is None or row.is_archived:
        raise ValueError(
            state.inspection(attached.channel)
            or "The lemon has no live row; bring it back with `lemonaid lemon resume`, then move it"
        )

    harness = resume_lines.of(row.channel)
    if not harness.takes_prompt:
        raise ValueError("Move supports Claude and Codex sessions")

    idle(row, force)
    where = location.of(row.metadata, row.switch_source)
    if where.front_end != destination.front_end:
        raise ValueError("The lemon's terminal changed since its destination was chosen")

    found = pick.named(where.front_end)
    if found is None or found.start is None:
        raise ValueError(f"lemonaid can't start a lemon in {where.front_end or 'its terminal'}")

    if Path(str(row.metadata.get("cwd") or "")).resolve() == Path(destination.directory):
        raise ValueError(f"The lemon already works in {destination.directory}")

    needs_trust = harness_launches.of(row.channel).needs_trust(
        Path(destination.directory), config.places.root_for(destination.directory)
    )
    if needs_trust and dev_sandbox.active():
        raise ValueError(
            f"The harness doesn't trust {destination.directory} yet, and a move from a sandbox "
            "records no trust in your own harness config. Start the harness there once and "
            "accept its prompt, then move the lemon"
        )

    native.refresh(row.channel)
    recorded = native.binding(row.channel)
    if not recorded or recorded["session_id"] != row.metadata.get("session_id"):
        raise ValueError(
            "No process binding for this native session; obtain a fresh hook observation"
        )

    source = process.Identity(**recorded["identity"])
    if not process.same(source) or row.metadata.get("tty") != "/dev/" + source.tty:
        raise ValueError("The native process no longer owns the recorded terminal")

    in_reach(source)
    argv = launch_args.argv(source.pid)
    if reason := harness_launches.unclaimable(shlex.join(argv)):
        raise ValueError(reason)

    patch = _location_patch(destination, found.terminal.workspace_key)
    prompt = PROMPT.format(directory=destination.directory)
    planned = launch.launch(moved(row, patch), config, prompt, flags=carried.flags(harness, argv))
    if planned is None or not planned.prompted or planned.cwd != destination.directory:
        raise ValueError(
            "The configured resume command cannot resume in the destination with move instructions"
        )

    # The planned line is wrapped in `env`, so check the command the front end will run.
    server = harness_launches.server(planned.line)
    resumable = build_resume_command(config, row.channel, moved(row, patch).metadata)
    if (
        resumable
        and not server
        and (reason := harness_launches.unclaimable(shlex.join(resumable[1])))
    ):
        raise ValueError(reason)
    if server:
        server.require_trust(planned.line, Path(planned.cwd), interactive)

    return {
        "kind": "move",
        "channel": row.channel,
        "lemon_id": identity.from_path(attached.path),
        "source": dataclasses.asdict(source),
        "from": {
            "cwd": str(row.metadata.get("cwd") or ""),
            "workspace": where.workspace,
            "instance": where.instance,
            "tty": where.tty,
        },
        "destination": dataclasses.asdict(destination),
        "patch": patch,
        "prompt": prompt,
        "line": planned.line,
        "environment": planned.environment,
        "cwd": planned.cwd,
        "force": force,
        "interactive": interactive,
        "claude_trust": needs_trust,  # record the harness's trust in the destination before the stop
    }
