"""Replace the outgoing harness in its original pane after readiness."""

import shlex
import sqlite3
import typing as ty
from pathlib import Path

from ...config import load_config
from ...harness import resume_lines
from ...inbox import db
from ...launch import command, harness_launches, resolve
from ...launch.model_choice import NO_CHOICE, Choice
from ...launch.restart import native
from ...restore import carried
from ...resume import build_resume_command
from . import executable as handoff_executable
from . import harnesses
from . import pane as handoff_tmux


class Receiver(ty.NamedTuple):
    """What starts the new lemon."""

    line: str
    harness: str = ""  # as in `harness_launches`


def configured(name: str, choice: Choice = NO_CHOICE, fallback: str = "") -> Receiver:
    config = load_config().tmux_session
    if (
        fallback
        and name not in config.templates
        and name not in config.launch.presets
        and not (name == "default" and config.launch.default)
    ):
        name = fallback

    resolved = resolve.resolve(config, name, choice=choice)
    if not resolved.line.strip():
        raise ValueError(f"Tmux-session template {name!r} has no harness command")

    return Receiver(resolved.line, resolved.harness)


def requested(row: sqlite3.Row, fallback: str = "") -> Receiver:
    """What *row*'s handoff asked to start."""
    return configured(
        row["launch_name"] or row["harness"], Choice(row["model"], row["effort"]), fallback
    )


def for_pane(row: sqlite3.Row) -> Receiver:
    """`requested`, for a launch in the outgoing lemon's pane. Raises ValueError if that lemon
    could not accept the brief from there."""
    receiver = requested(row)
    shlex.split(receiver.line)
    if error := harness_launches.unclaimable(*receiver):
        raise ValueError(error)
    if server := harness_launches.server(*receiver):
        raise ValueError(server.handoff_refused)

    return receiver


def destination(name: str, choice: Choice = NO_CHOICE) -> str:
    """The harness *name* starts. `openclaw:<agent-id>` is OpenClaw, in that agent. Raises
    ValueError if it can't be started with *choice*."""
    direct = name if name in harnesses.HARNESSES else ""
    if name.startswith("openclaw:") and name != "openclaw:":
        direct = "openclaw"
    if direct and harnesses.named(direct).start is not None:
        if any(choice):
            raise ValueError(f"{direct} starts the new lemon on its agent's own model")

        return direct

    line, stated = configured(name, choice)
    backend = (
        stated
        or handoff_executable.harness_executable(line, harnesses.HARNESSES)
        or harness_launches.anywhere(shlex.split(line)[0]).name
        or direct
    )
    if backend not in harnesses.HARNESSES:
        known = ", ".join(sorted(harnesses.HARNESSES))
        raise ValueError(
            f"Handoff destination {name!r} must run one of: {known}. If its preset runs another "
            "program that starts one, set `harness` to that one and `command` to the program"
        )

    return backend


def _resumed_on_its_server(channel: str, argv: list[str]) -> list[str]:
    """*argv*, the outgoing lemon's resume line, on its harness's shared server if it ran
    there, which still holds its session."""
    harness = resume_lines.of(channel)
    return carried.apply(harness, argv, carried.server(harness, native.recorded_argv(channel)))


def run(conn, row) -> None:
    receiver = for_pane(row)
    source = db.get_by_channel(conn, row["source"], unread_only=False)
    directory = Path(str(source.metadata.get("cwd"))) if source else None
    if directory is None or not directory.is_dir():
        raise ValueError("The outgoing lemon's working directory is unavailable")
    if not source or not (
        resume := build_resume_command(load_config(), row["source"], source.metadata)
    ):
        raise ValueError("The outgoing session has no usable resume command")
    if not resume[1] or not Path(resume[0]).is_dir():
        raise ValueError("The outgoing session cannot be resumed from its recorded directory")

    prompt = (
        f"Read {row['path']}, especially ## Handoff. Rearm ## Waiters, then run "
        f"lemonaid brief handoff accept {row['token']}. "
        f"Your brief will attach only after that acknowledgement."
    )
    typed, environment = command.harness_line(
        receiver.line,
        directory,
        prompt,
        command.writable_roots(load_config().tmux_session),
        harness=receiver.harness,
    )
    pane_id = row["source_pane_id"]
    window_id = row["source_window_id"]
    if row["phase"] == "requested":
        state = handoff_tmux.pane_process(pane_id, window_id)
        if (
            state is None
            or state[1]
            or handoff_tmux.current_command(pane_id) != row["source_command"]
        ):
            raise ValueError("The outgoing pane changed before launch")
        previous = handoff_tmux.remain_on_exit(pane_id)
        if previous not in ("on", "off", "failed"):
            raise ValueError("Could not inspect the outgoing pane's exit behavior")
        if not handoff_tmux.set_remain_on_exit(pane_id, "on"):
            raise ValueError("Could not preserve the pane for recovery")

        conn.execute(
            """UPDATE brief_handoffs SET phase = 'prepared', target_window = ?,
               target_window_id = ?, target_pane_id = ?, source_pid = ?,
               remain_on_exit = ?, resume_line = ?, resume_cwd = ? WHERE token = ?""",
            (
                row["source_window"],
                window_id,
                pane_id,
                state[0],
                previous,
                shlex.join(_resumed_on_its_server(row["source"], resume[1])),
                resume[0],
                row["token"],
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM brief_handoffs WHERE token = ?", (row["token"],)
        ).fetchone()

    state = handoff_tmux.pane_process(pane_id, window_id)
    if state is None:
        raise ValueError("The reserved pane changed before launch")
    if state[0] != row["source_pid"]:
        # The prior respawn may have succeeded just before the coordinator died.
        # The tokened accept can still finish, but we cannot safely roll it back.
        raise ValueError("Pane process changed during launch; inspect before retrying")
    if state[1]:
        raise ValueError("The outgoing pane exited before launch")

    if error := handoff_tmux.respawn(
        pane_id, directory, typed, {**environment, "LEMONAID_HANDOFF_TOKEN": row["token"]}
    ):
        raise ValueError(f"Could not launch the new harness: {error}")
    target = handoff_tmux.pane_process(pane_id, window_id)
    if target is None or target[0] == row["source_pid"]:
        raise ValueError("Could not verify the replacement pane process")
    conn.execute(
        "UPDATE brief_handoffs SET phase = 'launched', target_pid = ? WHERE token = ?",
        (target[0], row["token"]),
    )
    conn.commit()
