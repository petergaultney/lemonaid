"""The files, directories and processes a subscription's detector reads on this machine."""

import os
import time
import typing as ty
from pathlib import Path

from . import briefs_events, subscriptions

LOCAL = frozenset({"doc", "file", "briefs", "command"})  # kinds that read nothing else


class Sources(ty.NamedTuple):
    paths: list[Path]
    contents: list[Path]  # directories whose files' contents the detector reads
    pids: list[int] = []


def of(spec: subscriptions.Subscription) -> Sources:
    """What a subscription's detector reads from disk; PR and repo detectors read GitHub, and a
    watch source's hears from its plugin."""
    if spec.kind in ("doc", "file"):
        targets = [Path(target) for target in spec.target]
        return Sources([t for t in targets if not t.is_dir()], [t for t in targets if t.is_dir()])

    if spec.kind == "briefs":
        return Sources(briefs_events.brief_paths(spec.target[0], spec.lemons, spec.orphans), [])

    if spec.kind == "command":
        return Sources([], [], [int(spec.target[0])])

    return Sources([], [])


def _stat(path: Path | str) -> tuple[int, int] | None:
    try:
        found = os.stat(path)
    except OSError:
        return None

    return found.st_mtime_ns, found.st_size


def _listing(directory: Path) -> list[tuple[str, tuple[int, int] | None]]:
    try:
        with os.scandir(directory) as entries:
            return sorted((e.name, _stat(e.path)) for e in entries if e.is_file())
    except OSError:
        return []


def stamp(sources: Sources) -> tuple:
    """Changes whenever a source does, so a poll that finds a change without an event settles it."""
    return (
        tuple(_stat(path) for path in sources.paths),
        tuple((_stat(d), tuple(_listing(d))) for d in sources.contents),
    )


def changed_within(sources: Sources, seconds: float) -> bool:
    """Whether a source changed in the last *seconds*, or can't be found."""
    found = [_stat(path) for path in sources.paths]
    for directory in sources.contents:
        found += [_stat(directory), *(stat for _, stat in _listing(directory))]
    return any(stat is None or time.time() - stat[0] / 1e9 < seconds for stat in found)
