"""The SSH keys a GitHub user publishes at `https://github.com/<login>.keys`, cached on disk.

A copy younger than the caller's limit is used as it is. An older one is refetched; when
GitHub can't be reached, the copy is used whatever its age.
"""

import datetime
import os
import urllib.error
import urllib.request
from collections import abc
from pathlib import Path

from .. import slots
from ..home import journal
from ..log import get_logger
from . import sshsig

_log = get_logger("po_box.github_keys")

_TIMEOUT = 5  # seconds
_MAX_BYTES = 64 * 1024

Fetch = abc.Callable[[str], str]  # login -> the text GitHub serves; raises OSError


def cache_dir() -> Path:
    state = os.environ.get("LEMONAID_STATE_DIR") or "~/.local/state/lemonaid"
    return Path(state).expanduser() / "po-box" / "github-keys"


def from_github(login: str) -> str:
    request = urllib.request.Request(
        f"https://github.com/{login}.keys", headers={"User-Agent": "lemonaid"}
    )
    try:
        with slots.yielded(), urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            return response.read(_MAX_BYTES).decode("utf-8")
    except (urllib.error.URLError, UnicodeError, TimeoutError) as error:
        raise OSError(f"can't fetch {login}'s keys from GitHub: {error}") from error


def _age(path: Path, now: datetime.datetime) -> datetime.timedelta | None:
    try:
        return now - datetime.datetime.fromtimestamp(path.stat().st_mtime, datetime.UTC)
    except FileNotFoundError:
        return None


def refresh(login: str, cache: Path, fetch: Fetch) -> list[str]:
    """Fetch *login*'s keys now and cache them; raises OSError when GitHub can't be reached."""
    text = fetch(login)
    cache.mkdir(parents=True, exist_ok=True)
    journal.write_atomic(cache / f"{login}.keys", text)
    return sshsig.public_keys(text)


def keys(
    login: str,
    max_age: datetime.timedelta,
    cache: Path,
    fetch: Fetch,
    now: datetime.datetime,
) -> list[str] | None:
    """*login*'s public keys, or None when GitHub can't be reached and nothing is cached."""
    path = cache / f"{login}.keys"
    age = _age(path, now)
    if age is None or age > max_age:
        try:
            return refresh(login, cache, fetch)
        except OSError as error:
            _log.warning("%s; using the cached copy if there is one", error)

    try:
        return sshsig.public_keys(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as error:
        _log.warning("no usable cached keys for %s: %s", login, error)
        return None
