"""Registering a lemon's push scout with the scout host, starting the host if none runs."""

import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from ..harness import command_environment
from ..harness.claude import session_socket
from ..inbox import db
from ..log import get_logger
from . import scout_roster

_log = get_logger("watch.scout_start")


NO_HOST = "LEMONAID_NO_SCOUT_HOST"  # set, a process never starts a host: for a test's subprocesses


_UNIT_OWN = frozenset({"INVOCATION_ID", "JOURNAL_STREAM", "SYSTEMD_EXEC_PID"})  # systemd sets these


def _in_own_unit(command: list[str], env: dict[str, str], log: Path) -> list[str]:
    """*command* as a transient systemd user unit, so the host outlives the unit that started it.

    A process started from inside a service (an OpenClaw gateway's shell command, say) is
    killed with that service's cgroup when the service restarts, however detached it is.
    """
    return [
        "systemd-run",
        "--user",
        "--collect",
        "--quiet",
        f"--unit=lemonaid-scout-host-{uuid.uuid4().hex[:8]}",  # a second host exits on the lock
        f"--working-directory={Path.home()}",
        f"--property=StandardOutput=append:{log}",
        f"--property=StandardError=append:{log}",
        *(f"--setenv={k}={v}" for k, v in env.items() if k not in _UNIT_OWN and "\n" not in v),
        *command,
    ]


def refusal() -> str:
    """Why this process must not start a host, or ""."""
    return command_environment.refusal(os.environ, "a scout host")


def _spawn() -> str:
    """Start a host; why this process must not, or ""."""
    if os.environ.get(NO_HOST):
        return ""

    if why := refusal():
        _log.warning("no scout host was started: %s", why)
        return why

    log = scout_roster.log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "lemonaid", "watch", "host"]
    env = {
        **command_environment.for_background(os.environ),
        "LEMONAID_DB": str(db.get_db_path()),
        "CLAUDE_CONFIG_DIR": str(session_socket.claude_dir()),
    }
    scout_roster.mark_starting()
    if os.environ.get("INVOCATION_ID") and shutil.which("systemd-run"):
        subprocess.run(_in_own_unit(command, env, log), check=True, timeout=30)
        return ""

    with log.open("a") as out:
        subprocess.Popen(
            command,
            env=env,
            cwd=Path.home(),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
        )
    return ""


def ensure_host() -> str:
    """Start a host if none runs; why this process must not, or "" (also if one is on its way)."""
    if scout_roster.host_pid():
        return ""

    why = _spawn()
    return "" if scout_roster.host_coming() or scout_roster.host_pid() else why


def host(lemon_id: str, channel: str, thread: str, cwd: str) -> str:
    """Register the lemon's scout and start the host if none runs; the refusal, as `ensure_host`.

    A host that is exiting re-reads the registrations after releasing its lock, so a
    registration written while it exits is never left without a host.
    """
    scout_roster.register(lemon_id, channel, thread, cwd)
    return ensure_host()
