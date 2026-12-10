"""The `[po-box]` table: the shared folders that hold PO boxes, and whose lemons this machine registers."""

import os
import sys
from collections import abc
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Folder:
    root: Path
    owner: str  # this machine's folder name under the root's lemons/


@dataclass(frozen=True)
class PoBoxConfig:
    folders: tuple[Folder, ...] = ()  # none: no PO boxes on this machine
    keep_read_days: int = 7


def attached(config: PoBoxConfig) -> list[Folder]:
    """The configured folders that are there now; a detached one is skipped, never created."""
    return [folder for folder in config.folders if folder.root.is_dir()]


def _warn(key: str, expected: str) -> None:
    print(f"Warning: [po-box] {key} must be {expected}", file=sys.stderr)


def _root(raw: object) -> Path | None:
    if raw is None or raw == "":
        return None

    if not isinstance(raw, str):
        _warn("root", "a folder path")
        return None

    return Path(raw).expanduser()


def _safe(name: str) -> bool:
    return bool(name) and not name.startswith(".") and "/" not in name and "\\" not in name


def _owner(raw: object, default: str) -> str:
    if raw is None:
        return default

    if not isinstance(raw, str) or not _safe(raw):
        _warn("owner", "a name that is safe as one folder name")
        return ""

    return raw


def _keep(raw: object) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
        _warn("keep_read_days", "a whole number of at least 1")
        return PoBoxConfig.keep_read_days

    return raw


def _tables(data: dict) -> abc.Iterator[dict]:
    yield data  # the single-folder form: `root` and `owner` in `[po-box]` itself
    raw = data.get("folders", [])
    if not isinstance(raw, list) or not all(isinstance(table, dict) for table in raw):
        _warn("folders", "an array of tables, [[po-box.folders]]")
        return

    yield from raw


def _folders(data: dict) -> abc.Iterator[Folder]:
    user = os.environ.get("USER", "")
    default = _owner(data.get("owner"), user if _safe(user) else "")
    seen: set[Path] = set()
    for table in _tables(data):
        root = _root(table.get("root"))
        owner = _owner(table.get("owner"), default) if table is not data else default
        if root is None or not owner or root in seen:
            continue

        seen.add(root)
        yield Folder(root, owner)


def parse(data: dict) -> PoBoxConfig:
    return PoBoxConfig(
        folders=tuple(_folders(data)),
        keep_read_days=_keep(data.get("keep_read_days", PoBoxConfig.keep_read_days)),
    )
