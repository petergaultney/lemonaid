"""The record of which alerts have fired, so restarts don't repeat them."""

import json
from pathlib import Path

from ..home import journal
from . import paths


def _file() -> Path:
    return paths.usage_dir() / "alerted.json"


def load() -> dict[str, dict]:
    return json.loads(_file().read_text()) if _file().exists() else {}


def save(state: dict[str, dict]) -> None:
    """Each save writes its own temporary file, so watchers saving at once never rename
    one another's."""
    _file().parent.mkdir(parents=True, exist_ok=True)
    journal.write_atomic(_file(), json.dumps(state))
