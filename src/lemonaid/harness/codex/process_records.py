"""The Codex processes lemonaid's hooks recorded (`launch/restart/native.py`), one file per thread.

The scout host asks about every Codex lemon's process from that lemon's own thread, often
all at once, and records outlive their processes, so a folder holds thousands. Callers that
ask while a scan is running share the next one. A scan that began before a caller asked is
never its answer, so sharing can't hide a record written before the question.
"""

import json
import os
import threading
import time
import typing as ty
from pathlib import Path

from ...launch.restart import process, state


class Record(ty.NamedTuple):
    when: float  # Unix seconds
    thread: str
    identity: process.Identity


class _Scan(ty.NamedTuple):
    folder: Path
    began: float  # monotonic
    files: list[tuple[str, float]]  # each record's path and when it was written
    read: dict[str, Record | None]  # by path, filled as callers need them


_lock = threading.Lock()
_latest = _Scan(Path(), float("-inf"), [], {})


def _files(folder: Path) -> list[tuple[str, float]]:
    files = []
    try:
        entries = list(os.scandir(folder))
    except FileNotFoundError:
        return files

    for entry in entries:
        if entry.name.startswith("native-"):
            try:
                files.append((entry.path, entry.stat().st_mtime))
            except OSError:
                continue
    return files


def _scan() -> _Scan:
    global _latest
    folder = state.root()
    asked = time.monotonic()
    with _lock:
        if _latest.folder != folder or _latest.began <= asked:
            began = time.monotonic()
            _latest = _Scan(folder, began, _files(folder), {})

        return _latest


def _record(path: str, when: float) -> Record | None:
    try:
        binding = json.loads(Path(path).read_text())
        identity = process.Identity(**binding["identity"])
        thread = binding.get("session_id")
    except (OSError, ValueError, KeyError, TypeError):
        return None

    if Path(identity.executable).name != "codex" or not isinstance(thread, str):
        return None

    return Record(when, thread, identity)


def since(when: float) -> list[Record]:
    """Every Codex process a hook recorded at *when* or later."""
    scan = _scan()
    recent = [(path, written) for path, written in scan.files if written >= when]
    for path, written in recent:
        if path not in scan.read:
            scan.read[path] = _record(path, written)
    return [record for path, _ in recent if (record := scan.read[path]) is not None]
