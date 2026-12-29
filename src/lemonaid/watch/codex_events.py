"""Delivering a waiter's events into a Codex thread, and the `--codex-thread` option that asks for it."""

import argparse
import os
import pathlib
import shutil
import subprocess
import tempfile
import typing as ty

from ..harness.codex import channels, outside, processes
from ..harness.openclaw import sessions
from ..launch.restart import gates
from ..log import get_logger
from . import delivery

_log = get_logger("watch.delivery")
LISTED_WITHIN = 2.0  # a scout host's Codex scouts look at once, so one listing serves them all


def executable(thread: str) -> str:
    """The executable of the Codex process that has *thread* open, else `codex` from PATH."""
    return processes.executable(thread, LISTED_WITHIN) or "codex"


def setup_problem(executable: str = "codex") -> str:
    """Why `codex queue` would fail from this process, or "" - checked before waiting, not at the first event."""
    if not shutil.which(executable):
        return (
            f"`{executable}` is not on PATH"
            if executable == "codex"
            else f"{executable} is not executable"
        )

    home = pathlib.Path(os.environ.get("CODEX_HOME", pathlib.Path.home() / ".codex"))
    try:
        with tempfile.NamedTemporaryFile(dir=home, prefix=".watch-probe-"):
            pass  # a name of its own, since the scout host probes from many threads at once
    except OSError as e:
        return f"cannot write {home} ({e}), so `codex queue` would fail; run the waiter outside the sandbox"
    return ""


def add_argument(ap: argparse.ArgumentParser) -> None:
    ap.add_argument(
        "--codex-thread",
        nargs="?",
        const=None,
        default="",
        metavar="THREAD_ID",
        help="queue one event into this Codex thread (bare: $CODEX_THREAD_ID) and exit instead of printing events forever",
    )


def thread_of(arg: str | None) -> tuple[str, str]:
    """(thread, problem) for `--codex-thread`: its value, or this process's own thread when given bare.

    The bare form keeps `$CODEX_THREAD_ID` out of the command line: Codex matches its
    allow rules only against commands without shell expansions.
    """
    if arg is not None:
        return arg, ""

    thread = os.environ.get("CODEX_THREAD_ID", "")
    return thread, "" if thread else "--codex-thread without a THREAD_ID needs CODEX_THREAD_ID set"


def own_thread(channel: str) -> str:
    """This process's own thread when a Codex lemon runs it, or "". *channel* is the lemon it
    was told to act for, if any."""
    if channel.startswith("claude:") or sessions.hosted():  # OpenClaw's thread isn't its lemon's
        return ""

    return os.environ.get("CODEX_THREAD_ID", "")


def queue_text(thread: str, kind: str, text_of: ty.Callable[[str], str]) -> delivery.Deliver:
    """Queues `text_of(message)` into a Codex thread, held by the alias gate like any Codex delivery."""

    def queue(message: str) -> None:
        if why := outside.refusal(thread):
            raise delivery.Failed(f"not queued into Codex thread {thread}: {why}")

        found = executable(thread)
        try:
            result = subprocess.run(
                [
                    found,
                    "queue",
                    "--thread",
                    thread,
                    "--message",
                    text_of(message),
                ],
                capture_output=True,
                text=True,
            )
        except OSError as e:
            raise delivery.Failed(f"could not run {found} queue ({e})") from e

        if result.returncode != 0:
            raise delivery.Failed(
                f"{found} queue exited {result.returncode}: "
                + ((result.stderr or result.stdout).strip()[-500:] or "no output")
            )

        _log.info("queued a %s event into Codex thread %s", kind, thread)

    def deliver(message: str) -> None:
        gates.deliver(channels.channel(thread), queue)(message)

    return deliver


def to_thread(thread: str, kind: str, instruction: str) -> delivery.Deliver:
    """Queues `<kind> event: <message>. <instruction>` into a Codex thread."""
    return queue_text(thread, kind, lambda message: f"{kind} event: {message}. {instruction}")


def output(thread: str, kind: str, instruction: str) -> tuple[str, delivery.Deliver]:
    """(why it can't be used, or "", where a waiter's events go): *thread*, or stdout without one."""
    if not thread:
        return "", delivery.to_stdout

    return setup_problem(), to_thread(thread, kind, instruction)
