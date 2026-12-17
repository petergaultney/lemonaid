"""The filter programs a watch may run: executables in one trusted folder, `[slack]
filters_dir`, by default `slack-filters` beside lemonaid's config file.

A watch names a program by its path in that folder, never a command, so editing a brief alone
cannot start a program nobody put there. The program runs in its own folder, since the scout
host's working directory is unrelated.
"""

import os
import typing as ty
from pathlib import Path


class Filter(ty.NamedTuple):
    name: str
    argv: tuple[str, ...]
    cwd: str


class Refused(ValueError):
    pass


def default_folder() -> Path:
    config = os.environ.get("LEMONAID_CONFIG")
    beside = Path(config).expanduser().parent if config else Path.home() / ".config" / "lemonaid"
    return beside / "slack-filters"


def find(name: str, folder: Path) -> Filter:
    """The program at *name* in *folder*, or an absolute path inside it. A symlink in the
    folder may point anywhere: putting it there is the same choice as putting a program there."""
    root = Path(os.path.abspath(folder.expanduser()))
    path = Path(os.path.normpath(root / name))
    if path == root or not path.is_relative_to(root):
        raise Refused(f"{name} is not in {root}, the folder Slack filters run from")
    if not path.is_file() or not os.access(path, os.X_OK):
        raise Refused(f"no executable program at {path}")

    return Filter(name, (str(path),), str(path.parent))


def fingerprint(f: Filter) -> tuple:
    """Changes when the program file changes, so a filter that exited runs again once its
    program is edited."""

    def stamp(word: str) -> int:
        try:
            return (Path(f.cwd) / word).stat().st_mtime_ns
        except (OSError, ValueError):
            return 0

    return (f, tuple(stamp(word) for word in f.argv))
