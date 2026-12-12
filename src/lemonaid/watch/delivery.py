"""Delivery adapters: how a waiter hands one event to the lemon it wakes.

Event detection (doc_events.py) never knows which harness it is waking. Each adapter takes
the event message and either delivers it or raises `Failed`; a waiter records an event as
reported only after its delivery succeeds.
"""

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import typing as ty
from collections import abc

from ..harness.codex import channels, processes
from ..launch.restart import gates
from ..log import get_logger

_log = get_logger("watch.delivery")
LISTED_WITHIN = 2.0  # a scout host's Codex scouts look at once, so one listing serves them all

Deliver = ty.Callable[[str], None]


class Failed(Exception):
    pass


class Labeled(str):
    """An event message with the few words its source gives for a one-line summary of the batch,
    how many events it holds, whether any is a comment, and, when it holds urgent mail, the
    IDs of all its mailbox messages."""

    label: str
    events: int
    comments: bool
    urgent: tuple[str, ...]

    def __new__(
        cls,
        message: str,
        label: str,
        events: int = 1,
        comments: bool = False,
        urgent: tuple[str, ...] = (),
    ) -> "Labeled":
        found = super().__new__(cls, message)
        found.label, found.events, found.comments, found.urgent = label, events, comments, urgent
        return found


def label_of(message: str) -> str:
    return message.label if isinstance(message, Labeled) else ""


def events_in(message: str) -> int:
    return message.events if isinstance(message, Labeled) else 1


def has_comments(message: str) -> bool:
    return message.comments if isinstance(message, Labeled) else False


def urgent_in(message: str) -> tuple[str, ...]:
    return message.urgent if isinstance(message, Labeled) else ()


def to_stdout(message: str) -> None:
    print(message, flush=True)


def codex_executable(thread: str) -> str:
    """The executable of the Codex process that has *thread* open, else `codex` from PATH."""
    return processes.executable(thread, LISTED_WITHIN) or "codex"


def codex_setup_problem(executable: str = "codex") -> str:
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


def add_codex_thread_argument(ap: argparse.ArgumentParser) -> None:
    ap.add_argument(
        "--codex-thread",
        nargs="?",
        const=None,
        default="",
        metavar="THREAD_ID",
        help="queue one event into this Codex thread (bare: $CODEX_THREAD_ID) and exit instead of printing events forever",
    )


def codex_thread(arg: str | None) -> tuple[str, str]:
    """(thread, problem) for `--codex-thread`: its value, or this process's own thread when given bare.

    The bare form keeps `$CODEX_THREAD_ID` out of the command line: Codex matches its
    allow rules only against commands without shell expansions.
    """
    if arg is not None:
        return arg, ""

    thread = os.environ.get("CODEX_THREAD_ID", "")
    return thread, "" if thread else "--codex-thread without a THREAD_ID needs CODEX_THREAD_ID set"


def queue_text(thread: str, kind: str, text_of: ty.Callable[[str], str]) -> Deliver:
    """Queues `text_of(message)` into a Codex thread, held by the alias gate like any Codex delivery."""

    def queue(message: str) -> None:
        executable = codex_executable(thread)
        try:
            result = subprocess.run(
                [
                    executable,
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
            raise Failed(f"could not run {executable} queue ({e})") from e

        if result.returncode != 0:
            raise Failed(
                f"{executable} queue exited {result.returncode}: "
                + ((result.stderr or result.stdout).strip()[-500:] or "no output")
            )

        _log.info("queued a %s event into Codex thread %s", kind, thread)

    def deliver(message: str) -> None:
        gates.deliver(channels.channel(thread), queue)(message)

    return deliver


def to_codex(thread: str, kind: str, instruction: str) -> Deliver:
    """Queues `<kind> event: <message>. <instruction>` into a Codex thread."""
    return queue_text(thread, kind, lambda message: f"{kind} event: {message}. {instruction}")


def openclaw_setup_problem(cli: str) -> str:
    return "" if shutil.which(cli) else f"`{cli}` is not on PATH"


def _last_json(stdout: str) -> dict[str, ty.Any] | None:
    """The CLI's JSON result: all of stdout, or else its last line that parses (it may print a banner first)."""
    for candidate in [stdout, *reversed(stdout.splitlines())]:
        try:
            parsed = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def openclaw_turn(
    session_key: str,
    cli: str,
    timeout_ms: int,
    text: abc.Callable[[str], str],
    until_final: bool = True,
) -> Deliver:
    """Runs one agent turn in `session_key` with `text(message)`, waiting for it to finish, or
    with *until_final* False only until the gateway accepts it.

    The idempotency key is derived from the message, so re-sending an event after a timeout
    that did reach the gateway does not start a second turn: the gateway reports it in flight.
    """

    def deliver(message: str) -> None:
        params = {
            "message": text(message),
            "sessionKey": session_key,
            "idempotencyKey": hashlib.sha1(f"{session_key}\0{message}".encode()).hexdigest(),
        }
        cp = subprocess.run(
            [
                cli,
                "gateway",
                "call",
                "agent",
                "--json",
                *(["--expect-final"] if until_final else []),
                "--params",
                json.dumps(params),
                "--timeout",
                str(timeout_ms),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if cp.returncode != 0:
            raise Failed(
                f"openclaw gateway call agent exited {cp.returncode}: {(cp.stderr or cp.stdout).strip()[-500:]}"
            )

        result = _last_json(cp.stdout)
        if result is None:
            raise Failed(f"openclaw gateway call agent printed no JSON: {cp.stdout.strip()[-500:]}")
        if result.get("ok") is False or result.get("status") == "error":
            raise Failed(f"openclaw agent turn failed: {json.dumps(result)[-500:]}")

    return deliver


def to_openclaw(session_key: str, me: str, hq_session: str, cli: str, timeout_ms: int) -> Deliver:
    """A watch-doc event as one agent turn in `session_key` (see `openclaw_turn`)."""

    def text(message: str) -> str:
        return "\n".join(
            [
                f"watch-doc event: {message}",
                "",
                "Use the watch-doc skill: re-read the document and reply inline to every unanswered comment thread,",
                f"signing each reply {me}; where a reply records an author ID, use {session_key}.",
                "This turn only answers comments: do not refile or move anything, and do not message the user directly.",
                f"If something needs the user outside the document, hand it to the user's session with sessions_send to {hq_session}.",
            ]
        )

    return openclaw_turn(session_key, cli, timeout_ms, text)
