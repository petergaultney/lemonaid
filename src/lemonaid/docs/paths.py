"""Where lemonaid keeps what it knows about docs: the index, the delivery log, and each
session's mode and context window."""

import hashlib
import os
from pathlib import Path


def state_dir() -> Path:
    return Path(os.environ.get("LEMONAID_STATE_DIR") or "~/.local/state/lemonaid").expanduser()


def deliveries() -> Path:
    return state_dir() / "doc-deliveries.jsonl"


def index() -> Path:
    return state_dir() / "docs" / "index.json"


def sessions() -> Path:
    """Where each session's docs mode is recorded."""
    return state_dir() / "docs" / "sessions"


_HOOKED = ("claude", "codex")


def _session_file(folder: Path, harness: str, session: str, suffix: str) -> Path:
    """Claude and Codex keep their `<harness>-<session>` names. Any other harness, whose name
    may hold a hyphen and whose session ID is its plugin's, gets a folder of its own under
    `harness/`, with a digest of the session ID, so IDs differing only in case stay apart
    on a case-insensitive file system."""
    if harness in _HOOKED:
        return folder / f"{harness}-{session}{suffix}"

    return folder / "harness" / harness / f"{hashlib.sha256(session.encode()).hexdigest()}{suffix}"


def session_mode(harness: str, session: str) -> Path:
    return _session_file(sessions(), harness, session, "")


def window(harness: str, session: str) -> Path:
    return _session_file(state_dir() / "docs" / "windows", harness, session, ".json")
