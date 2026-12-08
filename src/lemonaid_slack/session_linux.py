"""Where the Slack session's JSON lives on Linux: the Secret Service when a desktop keyring
answers, else a file only the user can read under lemonaid's state directory.

A host with no desktop session (a server) has no Secret Service, so `keyring` finds no backend
and the file is used. The file wins over the keyring when both hold a session: it is written
only when the keyring could not take the session (or was copied in by hand), and a successful
keyring save removes it. So a replacement saved during a keyring outage stays in effect when the
keyring recovers. A signout leaves a marker (`session.removed`) until the keyring confirms it
holds nothing, so an entry a keyring could not delete, or that a process without a backend could
not see, stays suppressed after the keyring answers again. A keyring that exists but fails (locked, erroring) is an error to the caller,
never an empty store. Nothing here logs or prints the value.
"""

import os
import stat
import tempfile
from pathlib import Path

from . import host

try:
    import keyring
    from keyring import errors as keyring_errors
except ImportError:  # the `slack` extra is not installed; the file is the only store
    keyring = None
    keyring_errors = None

SERVICE = "lemonaid-slack"
_ACCOUNT = "session"
_FILE = "session.json"
_REMOVED = "session.removed"


class StoreError(OSError):
    pass


def _path() -> Path:
    return host.state_dir() / _FILE


def _removed_path() -> Path:
    return host.state_dir() / _REMOVED


def _from_keyring() -> str | None:
    """None when no keyring exists or it holds nothing; StoreError when one exists and fails."""
    if keyring is None:
        return None

    try:
        return keyring.get_password(SERVICE, _ACCOUNT)
    except keyring_errors.NoKeyringError:
        return None
    except keyring_errors.KeyringError as error:
        raise StoreError(f"can't read the Slack session from the keyring: {error}") from error


def _to_keyring(value: str) -> bool:
    if keyring is None:
        return False

    try:
        keyring.set_password(SERVICE, _ACCOUNT, value)
    except keyring_errors.KeyringError:
        return False

    return True


def _from_file() -> str | None:
    path = _path()
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except FileNotFoundError:
        return None

    with os.fdopen(descriptor) as handle:
        mode = stat.S_IMODE(os.fstat(handle.fileno()).st_mode)  # the file read, not a path
        if mode & 0o077:
            raise StoreError(
                f"{path} is readable by others (mode {mode:o}); run `chmod 600 {path}` and try again"
            )

        return handle.read()


def _to_file(value: str) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, scratch = tempfile.mkstemp(dir=path.parent, prefix=f"{_FILE}.")  # always 0600
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(value)
        os.replace(scratch, path)  # readers see the old session or the new one, never a partial
    except BaseException:
        Path(scratch).unlink(missing_ok=True)
        raise


def read() -> str | None:
    if (found := _from_file()) is not None:
        return found

    if _removed_path().exists():
        return None

    return _from_keyring()


def write(value: str) -> None:
    if _to_keyring(value):
        _path().unlink(missing_ok=True)
    else:
        _to_file(value)

    _removed_path().unlink(missing_ok=True)  # a session saved after a signout is the live one


def remove() -> bool:
    """Whether there was a session to remove; StoreError if a keyring that exists would not
    delete its copy. Even then the session is no longer in effect: the marker suppresses it."""
    path = _path()
    existed = path.exists()
    _removed_path().parent.mkdir(parents=True, exist_ok=True)
    _removed_path().touch()
    path.unlink(missing_ok=True)
    if keyring is None:
        return existed  # a later install with the library must not find the old entry

    try:
        keyring.delete_password(SERVICE, _ACCOUNT)
    except keyring_errors.PasswordDeleteError:
        _removed_path().unlink(missing_ok=True)  # the keyring answered, and holds nothing

        return existed
    except keyring_errors.NoKeyringError:
        return existed  # no backend answers now; keep the marker for when one does
    except keyring_errors.KeyringError as error:
        raise StoreError(f"can't remove the Slack session from the keyring: {error}") from error

    _removed_path().unlink(missing_ok=True)

    return True
