"""Delivering a waiter's events into an OpenClaw session, each as one agent turn."""

import hashlib
import json
import shutil
import subprocess
import typing as ty
from collections import abc

from .. import dev_sandbox
from . import delivery


def setup_problem(cli: str) -> str:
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


def turn(
    session_key: str,
    cli: str,
    timeout_ms: int,
    text: abc.Callable[[str], str],
    until_final: bool = True,
) -> delivery.Deliver:
    """Runs one agent turn in `session_key` with `text(message)`, waiting for it to finish, or
    with *until_final* False only until the gateway accepts it.

    The idempotency key is derived from the message, so re-sending an event after a timeout
    that did reach the gateway does not start a second turn: the gateway reports it in flight.
    """

    def deliver(message: str) -> None:
        if why := dev_sandbox.refusal(()):  # its gateway runs it, never a sandbox's terminal
            raise delivery.Failed(f"no agent turn started in {session_key}: {why}")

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
            raise delivery.Failed(
                f"openclaw gateway call agent exited {cp.returncode}: {(cp.stderr or cp.stdout).strip()[-500:]}"
            )

        result = _last_json(cp.stdout)
        if result is None:
            raise delivery.Failed(
                f"openclaw gateway call agent printed no JSON: {cp.stdout.strip()[-500:]}"
            )
        if result.get("ok") is False or result.get("status") == "error":
            raise delivery.Failed(f"openclaw agent turn failed: {json.dumps(result)[-500:]}")

    return deliver


def to_session(session_key: str, me: str, cli: str, timeout_ms: int) -> delivery.Deliver:
    """A watch-doc event as one agent turn in `session_key` (see `turn`)."""

    def text(message: str) -> str:
        return "\n".join(
            [
                f"watch-doc event: {message}",
                "",
                "Use the watch-doc skill: re-read the document and reply inline to every unanswered comment thread,",
                f"signing each reply {me}; where a reply records an author ID, use {session_key}.",
                "This turn only answers comments: do not refile or move anything.",
            ]
        )

    return turn(session_key, cli, timeout_ms, text)
