"""The pairing files, kept beside the inbox database (and redirected with it, `LEMONAID_DB`) and
readable only by their owner. `stand pair` and `stand serve` are separate processes that change
the same files, so each change holds a lock on the file it changes."""

import contextlib
import fcntl
import json
import os
from collections import abc
from pathlib import Path

from ...inbox import db


def folder() -> Path:
    return db.get_db_path().parent / "grove-pairing"


def _write(path: Path, content: dict) -> None:
    temporary = path.with_suffix(".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(content, out, indent=2)
    temporary.replace(path)


def _read(path: Path) -> dict:
    try:
        found = json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return {}

    return found if isinstance(found, dict) else {}


def read(name: str) -> dict:
    return _read(folder() / name)


@contextlib.contextmanager
def held(name: str) -> abc.Iterator[dict]:
    """The file's content, with no other process changing it until the block ends. Nothing is written."""
    path = folder() / name
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path.with_suffix(".lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield _read(path)
    finally:
        os.close(fd)  # closing releases the lock


@contextlib.contextmanager
def changing(name: str) -> abc.Iterator[dict]:
    """The file's content, `held` and written back when the block ends."""
    with held(name) as content:
        yield content
        _write(folder() / name, content)
