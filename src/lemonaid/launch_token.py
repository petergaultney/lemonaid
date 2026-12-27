"""A token a launcher puts in a new lemon's environment, which its hooks record.

A brief waiting on the token goes to the lemon whose inbox row carries it,
whatever terminal that lemon runs in.

A Codex lemon on Codex's shared daemon runs its hooks in the daemon's environment, not
its launcher's, so the launcher records the token against the thread it created
(`launch/codex_hosted.py`) and the hooks read it from there.
"""

import os
import secrets

from .launch.restart import state

ENV = "LEMONAID_LAUNCH_TOKEN"
METADATA_KEY = "launch_token"


def new() -> str:
    return secrets.token_hex(8)


def metadata() -> dict[str, str]:
    """The calling lemon's token as inbox row metadata; {} when it was started without one."""
    token = os.environ.get(ENV, "")
    return {METADATA_KEY: token} if token else {}


def _thread_record(thread: str) -> str:
    return f"hosted-{thread}.json"


def record(thread: str, token: str) -> None:
    state.write(_thread_record(thread), {METADATA_KEY: token})


def recorded(thread: str) -> str:
    """The token recorded for Codex *thread* when lemonaid created it, or ""."""
    found = (state.read(_thread_record(thread)) or {}).get(METADATA_KEY)
    return found if isinstance(found, str) else ""
