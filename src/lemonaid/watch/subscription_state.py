"""Watch every readable source, retaining the list across an incomplete brief write."""

import json
import time
from collections import abc
from pathlib import Path

from . import cursors, subscriptions


def reported(root: Path) -> set[str]:
    try:
        return set(json.loads((root / "brief-problems.json").read_text()))
    except (OSError, ValueError):
        return set()


def read(
    path: Path,
    root: Path,
    cwd: Path,
    owner: str = "",
    vaults: tuple[Path, ...] = (),
    children_prs: abc.Set[tuple[str, ...]] = frozenset(),
    link_nudge: bool = True,
) -> tuple[list[subscriptions.Subscription], str]:
    saved = root / "subscriptions.md"
    text = path.read_text()
    if not text.strip() or not any(line.startswith("# ") for line in text.splitlines()):
        try:
            previous = saved.read_text()
        except FileNotFoundError:
            previous = ""
        specs = subscriptions.read(previous, cwd, owner, vaults, link_nudge, brief=path)
        problems = [
            "Incomplete brief header; "
            + (
                "keeping the last readable list."
                if previous
                else "no saved list; still watching the mailbox."
            )
        ]
    else:
        reading = subscriptions.report(
            text, cwd, owner, vaults, children_prs, link_nudge, brief=path
        )
        specs, problems = list(reading.specs), list(reading.problems)
        if not saved.exists() or saved.read_text() != text:
            cursors.write_text(saved, text)
    problems = [p.replace("\n", " ") for p in problems]
    seen = reported(root) & set(problems)
    cursors.write_json(root / "brief-problems.json", sorted(seen))
    new = [p for p in problems if p not in seen]
    message = (
        f"Invalid subscriptions in {path}:\n" + "\n".join(f"- {p}" for p in new) if new else ""
    )
    return specs, message


def remember(root: Path, problem: str) -> None:
    delivered = {line[2:] for line in problem.splitlines() if line.startswith("- ")}
    cursors.write_json(root / "brief-problems.json", sorted(reported(root) | delivered))


def _version(path: Path) -> tuple[int, int, int, int] | None:
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    except FileNotFoundError:
        return None


def reader(
    path: Path,
    root: Path,
    cwd: Path,
    owner: str,
    vaults: tuple[Path, ...],
    link_nudge: bool = True,
) -> abc.Callable[[abc.Set[tuple[str, ...]]], tuple[list[subscriptions.Subscription], str]]:
    """Cache one waiter's inputs; periodically resolve linked paths again for symlink changes."""
    cached: tuple[list[subscriptions.Subscription], str] | None = None
    previous: tuple = ()
    refreshed = 0.0

    def poll(
        children_prs: abc.Set[tuple[str, ...]],
    ) -> tuple[list[subscriptions.Subscription], str]:
        nonlocal cached, previous, refreshed
        version = (
            _version(path),
            _version(root / "subscriptions.md"),
            _version(root / "brief-problems.json"),
            frozenset(children_prs),
        )
        now = time.monotonic()
        if cached is None or version != previous or now - refreshed >= 30:
            cached = read(path, root, cwd, owner, vaults, children_prs, link_nudge)
            previous, refreshed = version, now
        return cached

    return poll
