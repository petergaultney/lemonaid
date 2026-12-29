"""Every process from one `ps -A`, with each terminal named as `ps -t` names it.

On macOS `ps -A` takes most of a second to name every process's terminal, and
listings that overlap wait on one another: five at once take two seconds each. Device
numbers cost nothing, so on macOS it lists those and they are named here from `/dev`.
"""

import calendar
import ctypes
import functools
import os
import stat
import subprocess
import sys
import time

_WORDS = {"lstart": 5}  # columns ps writes as several words: "Mon Nov 23 11:19:05 2026"
_LSTART = "%a %b %d %H:%M:%S %Y"


def in_sandbox(pid: int) -> bool:
    """Whether process *pid* runs in a macOS sandbox."""
    if sys.platform != "darwin":
        return False

    check = ctypes.CDLL("/usr/lib/libSystem.B.dylib").sandbox_check
    check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    return check(pid, None, 0) == 1


@functools.cache
def sandboxed() -> bool:
    """Whether this process runs in a macOS sandbox, such as a Codex lemon's shell, where
    running the setuid `ps` fails with `Operation not permitted`."""
    return in_sandbox(os.getpid())


def in_utc() -> dict[str, str]:
    """An environment for `ps` in which it writes `lstart` in UTC."""
    return {**os.environ, "TZ": "UTC0"}


def start_stamp(lstart: str) -> str:
    """Epoch seconds for an `lstart` `ps` wrote in UTC (`in_utc`), which a time zone change
    leaves alone; *lstart* itself when it isn't one."""
    try:
        return str(calendar.timegm(time.strptime(lstart, _LSTART)))
    except ValueError:
        return lstart


def _terminal_names() -> dict[int, str]:
    names = {}
    with os.scandir("/dev") as entries:
        for entry in entries:
            if not entry.name.startswith("tty") and entry.name != "console":
                continue
            try:
                found = os.stat(entry.path)
            except OSError:
                continue  # closed since the scan began
            if stat.S_ISCHR(found.st_mode):
                names[found.st_rdev] = entry.name
    return names


def _tty_name(tdev: str, names: dict[int, str]) -> str:
    """`ps -o tty`'s name for a `ps -o tdev` value such as `16/1`; `??` for no terminal."""
    major, _, minor = tdev.partition("/")
    if not (major.isdigit() and minor.isdigit()):
        return tdev

    return names.get(os.makedev(int(major), int(minor)), "??")


def listing(*columns: str, timeout: float | None) -> list[list[str]]:
    """Each process's `ps -A -ww -o` *columns*, the last split off whole, with its terminal
    as `ps -t` names it (`ttys004`, `pts/3`, `??`) in the place of a `tty` column, and its
    `lstart` as a `start_stamp`.

    Raises `OSError` or `subprocess.SubprocessError` when `ps` can't say, and
    `PermissionError` without running it in a sandbox.
    """
    if sandboxed():
        raise PermissionError("a sandbox refuses to run ps")

    tty_column = "tdev" if sys.platform == "darwin" else "tty"
    spec = ",".join(f"{tty_column if c == 'tty' else c}=" for c in columns)
    result = subprocess.run(
        ["ps", "-A", "-ww", "-o", spec],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=in_utc(),
    )
    result.check_returncode()

    by_device = tty_column == "tdev"
    names = _terminal_names() if by_device and "tty" in columns else {}
    words = [_WORDS.get(c, 1) for c in columns[:-1]]
    found = []
    for line in result.stdout.splitlines():
        fields = line.split(None, sum(words))
        if len(fields) <= sum(words) or not fields[-1].strip():
            continue

        row, at = [], 0
        for count in words:
            row.append(" ".join(fields[at : at + count]))
            at += count
        found.append(
            [
                _tty_name(value, names)
                if column == "tty" and by_device
                else start_stamp(value)
                if column == "lstart"
                else value
                for column, value in zip(columns, [*row, fields[-1].strip()], strict=True)
            ]
        )
    return found


def same_start(recorded: str, found: str) -> bool:
    """Whether a start recorded earlier is *found*, a `start_stamp` read now.

    A record written before starts were read in UTC holds `ps`'s local time, so it matches
    only while the clock keeps the time zone it was written in.
    """
    if recorded == found:
        return True

    try:
        return time.strptime(recorded, _LSTART)[:6] == time.localtime(int(found))[:6]
    except ValueError:
        return False
