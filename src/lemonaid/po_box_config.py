"""The `[po-box]` table: the shared folders that hold PO boxes, and whose lemons this machine registers."""

import os
import re
import sys
from collections import abc
from dataclasses import dataclass
from pathlib import Path

from . import dev_sandbox

LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")


@dataclass(frozen=True)
class Folder:
    root: Path
    owner: str  # this machine's folder name under the root's lemons/
    hold_unverified: bool = False  # deliver only verified mail from this folder


@dataclass(frozen=True)
class PoBoxConfig:
    folders: tuple[Folder, ...] = ()  # none: no PO boxes on this machine
    keep_read_days: int = 7
    keep_held_days: int = 30  # how long mail held back as unverified waits to become trusted
    github: str = ""  # with signing_key: sign mail sent from here as this GitHub user
    signing_key: Path | None = None  # a public key whose private half is in ssh-agent
    trust: frozenset[str] = frozenset()  # GitHub users whose signed mail counts as verified
    pin_keys: bool = False  # accept a trusted user's new GitHub keys only by hand
    unverified_note: str = ""  # added to the label of unsigned or unverified mail that is delivered


def attached(config: PoBoxConfig) -> list[Folder]:
    """The configured folders that are there now; a detached one is skipped, never created, and
    so is one outside the sandbox this command runs in."""
    return [
        folder
        for folder in config.folders
        if folder.root.is_dir() and not dev_sandbox.directory_refusal(folder.root)
    ]


def outside_sandbox(config: PoBoxConfig) -> str:
    """Which folder `attached` skips because it is outside the sandbox, or ""."""
    return dev_sandbox.directory_refusal(*(folder.root for folder in config.folders))


def _warn(key: str, expected: str) -> None:
    print(f"Warning: [po-box] {key} must be {expected}", file=sys.stderr)


def _path(raw: object, key: str) -> Path | None:
    if raw is None or raw == "":
        return None

    if not isinstance(raw, str):
        _warn(key, "a path")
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


def _keep(raw: object, key: str, default: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
        _warn(key, "a whole number of at least 1")
        return default

    return raw


def _github(raw: object) -> str:
    if raw is None or raw == "":
        return ""

    if not isinstance(raw, str) or not LOGIN.fullmatch(raw):
        _warn("github", "a GitHub user name")
        return ""

    return raw


def _trust(raw: object) -> frozenset[str]:
    """The GitHub users in `trust = { github = [...] }`; GitHub is the only trust root so far."""
    if not isinstance(raw, dict):
        _warn("trust", "a table of trust roots, such as trust = { github = [...] }")
        return frozenset()

    if unknown := sorted(set(raw) - {"github"}):
        _warn("trust", f"keyed by a supported trust root (github), not {', '.join(unknown)}")

    names = raw.get("github", [])
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        _warn("trust.github", "a list of GitHub user names")
        return frozenset()

    return frozenset(name for name in map(_github, names) if name)


def _hold(raw: object, default: bool) -> bool:
    if raw is None:
        return default

    if raw not in ("deliver", "hold"):
        _warn("unverified", '"deliver" or "hold"')
        return default

    return raw == "hold"


def _flag(raw: object, key: str) -> bool:
    if not isinstance(raw, bool):
        _warn(key, "true or false")
        return False

    return raw


def _note(raw: object) -> str:
    if not isinstance(raw, str):
        _warn("unverified_note", "a string")
        return ""

    return " ".join(raw.split())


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
    hold = _hold(data.get("unverified"), False)
    seen: set[Path] = set()
    for table in _tables(data):
        root = _path(table.get("root"), "root")
        owner = _owner(table.get("owner"), default) if table is not data else default
        if root is None or not owner or root in seen:
            continue

        seen.add(root)
        yield Folder(
            root, owner, _hold(table.get("unverified"), hold) if table is not data else hold
        )


def parse(data: dict) -> PoBoxConfig:
    return PoBoxConfig(
        folders=tuple(_folders(data)),
        keep_read_days=_keep(
            data.get("keep_read_days", PoBoxConfig.keep_read_days),
            "keep_read_days",
            PoBoxConfig.keep_read_days,
        ),
        keep_held_days=_keep(
            data.get("keep_held_days", PoBoxConfig.keep_held_days),
            "keep_held_days",
            PoBoxConfig.keep_held_days,
        ),
        github=_github(data.get("github")),
        signing_key=_path(data.get("signing_key"), "signing_key"),
        trust=_trust(data.get("trust", {})),
        pin_keys=_flag(data.get("pin_keys", False), "pin_keys"),
        unverified_note=_note(data.get("unverified_note", "")),
    )
