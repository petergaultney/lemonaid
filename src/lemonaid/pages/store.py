"""Where pages live, and copying one in: `pages/<brief stem>/<name>/` under lemonaid's state
directory, with an `index.html`.

A page belongs to a brief, by the brief file's stem, which archiving keeps. `add` copies into a
temporary folder beside the page and renames it over the old one, so a reader never meets half a
page. Only a short list of web file types is copied, and never a symlink, so the stand serves
nothing from outside the folder it was given.
"""

import contextlib
import fcntl
import os
import re
import secrets
import shutil
import typing as ty
from collections import abc
from pathlib import Path

INDEX = "index.html"
RESERVED = "_lemonaid"  # the stand's own files and the page's store, at the top of every page
MAX_BYTES = 10 * 1024 * 1024
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".csv": "text/csv; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".map": "application/json",
}
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


class Page(ty.NamedTuple):
    owner: str  # the brief's file stem
    name: str
    title: str
    changed: int  # the folder's mtime in ns: a new value each time the page is replaced
    path: Path


def root() -> Path:
    state = Path(os.environ.get("LEMONAID_STATE_DIR") or "~/.local/state/lemonaid").expanduser()
    return state / "pages"


def name_problem(name: str) -> str:
    if _NAME.fullmatch(name):
        return ""

    return f"{name!r} isn't a page name: lowercase letters, digits and -, at most 40"


def folder(owner: str, name: str) -> Path:
    return root() / owner / name


def _title(index: Path) -> str:
    try:
        head = index.read_text(errors="replace")[:20000]
    except OSError:
        return ""

    found = _TITLE.search(head)
    return " ".join(found.group(1).split()) if found else ""


def _page(owner: str, path: Path) -> Page | None:
    index = path / INDEX
    if not index.is_file() or name_problem(path.name):
        return None

    return Page(owner, path.name, _title(index) or path.name, path.stat().st_mtime_ns, path)


def of(owner: str) -> list[Page]:
    """*owner*'s pages, newest first."""
    mine = root() / owner
    found = [_page(owner, p) for p in mine.iterdir() if p.is_dir()] if mine.is_dir() else []
    return sorted((p for p in found if p), key=lambda p: p.changed, reverse=True)


def everyone() -> abc.Iterator[Page]:
    for owner in sorted(p.name for p in root().iterdir() if p.is_dir()) if root().is_dir() else ():
        yield from of(owner)


def _files(source: Path) -> tuple[list[tuple[Path, str]], str]:
    """(file, its path inside the page) for everything in *source*, or why it can't be a page."""
    if source.is_symlink():
        return [], f"{source} is a symlink"

    if source.is_file():
        return [(source, INDEX)], ""

    if not (source / INDEX).is_file():
        return [], f"{source} has no {INDEX}"

    found = []
    for path in sorted(source.rglob("*")):
        inside = path.relative_to(source).as_posix()
        if path.is_symlink():
            return [], f"{inside} is a symlink"
        if inside.split("/")[0] == RESERVED:
            return [], f"{RESERVED}/ is the stand's own, at the top of a page"
        if path.is_file():
            if path.suffix.lower() not in TYPES:
                return [], f"{inside}: a page holds only {', '.join(sorted(TYPES))} files"
            found.append((path, inside))
    return found, ""


@contextlib.contextmanager
def locked(owner: str, name: str) -> abc.Iterator[None]:
    """The page's comments, and whether it exists, to the caller alone across threads and
    processes. The lock file outlives the page, or two writers could hold different locks."""
    with open(root() / owner / f".{name}.comments.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def add(owner: str, name: str, source: Path) -> tuple[Page | None, str]:
    """Copy *source*, a file (its `index.html`) or a folder holding one, in as *owner*'s page
    *name*, replacing any page of that name. Returns the page, or why not."""
    if problem := name_problem(name):
        return None, problem

    files, problem = _files(source)
    if problem:
        return None, problem

    size = sum(path.stat().st_size for path, _ in files)
    if size > MAX_BYTES:
        return None, f"{size} bytes is more than a page may hold ({MAX_BYTES})"

    target = folder(owner, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = target.parent / f".{name}.{secrets.token_hex(4)}"
    for path, inside in files:
        (staged / inside).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, staged / inside)
    old = target.parent / f".{name}.old.{secrets.token_hex(4)}"
    with locked(owner, name):
        if target.exists():
            target.rename(old)
        staged.rename(target)
    shutil.rmtree(old, ignore_errors=True)
    return _page(owner, target), ""


def _seen_file(owner: str, name: str) -> Path:
    return root() / owner / f"{name}.seen"


def seen(owner: str, name: str) -> str:
    """What was last opened of the page, on any device, as `comments.log.latest` gives it, or ""."""
    try:
        return _seen_file(owner, name).read_text().strip()
    except OSError:
        return ""


def see(owner: str, name: str, latest: str) -> None:
    if name_problem(name) or not folder(owner, name).is_dir():
        return

    _seen_file(owner, name).write_text(latest)


def remove(owner: str, name: str) -> bool:
    """Remove the page, its store and its comments; whether there was one."""
    target = folder(owner, name)
    if name_problem(name) or not target.is_dir():
        return False

    with locked(owner, name):
        shutil.rmtree(target)
        (target.parent / f"{name}.comments.jsonl").unlink(missing_ok=True)
    shutil.rmtree(target.parent / f"{name}.state", ignore_errors=True)
    _seen_file(owner, name).unlink(missing_ok=True)
    return True
