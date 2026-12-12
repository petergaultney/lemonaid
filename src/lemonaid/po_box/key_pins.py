"""The keys a user has accepted for each trusted GitHub user, when they pin keys.

The first keys seen for a user are pinned. After that, only a key both pinned and still on
GitHub verifies: a key added on GitHub waits until the user accepts it, and one removed
there stops verifying as it would unpinned.
"""

import os
import uuid
from pathlib import Path

from ..home import journal
from . import sshsig


def pins_dir() -> Path:
    state = os.environ.get("LEMONAID_STATE_DIR") or "~/.local/state/lemonaid"
    return Path(state).expanduser() / "po-box" / "pinned-keys"


def pin(login: str, keys: list[str], pins: Path) -> None:
    pins.mkdir(parents=True, exist_ok=True)
    journal.write_atomic(pins / f"{login}.keys", "".join(f"{key}\n" for key in keys))


def _pin_first(login: str, keys: list[str], pins: Path) -> list[str]:
    """Pin *keys* unless another caller pinned first; the pinned keys either way."""
    pins.mkdir(parents=True, exist_ok=True)
    path = pins / f"{login}.keys"
    draft = pins / f".{login}.{uuid.uuid4().hex}"
    draft.write_text("".join(f"{key}\n" for key in keys), encoding="utf-8")
    try:
        os.link(draft, path)  # fails if the file exists, so the first pin can't be replaced
    except FileExistsError:
        return sshsig.public_keys(path.read_text(encoding="utf-8"))
    finally:
        draft.unlink()

    return keys


def accepted(login: str, current: list[str], pins: Path) -> list[str]:
    """Those of *current* (*login*'s keys on GitHub) that are pinned, pinning them if none are."""
    try:
        held = set(sshsig.public_keys((pins / f"{login}.keys").read_text(encoding="utf-8")))
    except FileNotFoundError:
        if not current:
            return []

        held = set(_pin_first(login, current, pins))

    return [key for key in current if key in held]
