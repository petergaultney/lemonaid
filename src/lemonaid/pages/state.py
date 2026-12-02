"""What a page saves for its lemon, and the token that names a page in a link.

Each key a page saves is a JSON file in `<name>.state/` beside the page, so replacing the page
keeps it. The token is an HMAC of the page's owner and name with a key kept in the pages folder:
it needs no table, lasts across restarts, and a removed page's token finds nothing.
"""

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
from collections import abc
from pathlib import Path

from . import store

MAX_VALUE_BYTES = 64 * 1024
MAX_PAGE_BYTES = 1024 * 1024
_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def _secret() -> bytes:
    path = store.root() / "token-key"
    try:
        return path.read_bytes()
    except FileNotFoundError:
        path.parent.mkdir(parents=True, exist_ok=True)
        made = secrets.token_bytes(32)
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(made)
        except FileExistsError:  # another process made it first
            return path.read_bytes()
        return made


def token(owner: str, name: str) -> str:
    return hmac.new(_secret(), f"{owner}/{name}".encode(), hashlib.sha256).hexdigest()[:32]


def by_token(found: str) -> store.Page | None:
    return next(
        (p for p in store.everyone() if hmac.compare_digest(token(p.owner, p.name), found)), None
    )


def _folder(page: store.Page) -> Path:
    return page.path.parent / f"{page.name}.state"


def key_problem(key: str) -> str:
    if _KEY.fullmatch(key):
        return ""

    return f"{key!r} isn't a key: letters, digits, _ and -, at most 64"


def load(page: store.Page, key: str) -> object:
    """The JSON value saved under *key*; raises KeyError when there is none, or *key* isn't one."""
    if key_problem(key):
        raise KeyError(key)

    try:
        return json.loads((_folder(page) / f"{key}.json").read_text())
    except (FileNotFoundError, ValueError) as error:
        raise KeyError(key) from error


def everything(page: store.Page) -> dict[str, object]:
    held = _folder(page)
    found = sorted(held.glob("*.json")) if held.is_dir() else []
    return {path.stem: json.loads(path.read_text()) for path in found}


@contextlib.contextmanager
def _locked(held: Path) -> abc.Iterator[None]:
    """The page's store to itself, across threads and processes, while it checks its total and
    writes: two saves that each counted the other's absence would together pass the cap."""
    with open(held / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save(page: store.Page, key: str, sent: bytes) -> str:
    """Save *sent*, a JSON document, under *key*; returns why not, or ""."""
    if problem := key_problem(key):
        return problem

    if len(sent) > MAX_VALUE_BYTES:
        return f"a value may be at most {MAX_VALUE_BYTES} bytes"

    try:
        json.loads(sent)
    except ValueError:
        return "a value must be JSON"

    held = _folder(page)
    held.mkdir(exist_ok=True)
    path = held / f"{key}.json"
    with _locked(held):
        others = sum(p.stat().st_size for p in held.glob("*.json") if p != path)
        if others + len(sent) > MAX_PAGE_BYTES:
            return f"a page may keep at most {MAX_PAGE_BYTES} bytes"

        staged = held / f".{key}.{secrets.token_hex(4)}"
        staged.write_bytes(sent)
        staged.replace(path)
    return ""
