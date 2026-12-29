"""The exact argv and environment a running process was started with.

`ps` joins arguments with spaces, which loses the boundaries inside a `--settings` JSON
string, so this reads the kernel's copy instead.
"""

import ctypes
import ctypes.util
import itertools
import os
import struct
import sys
from pathlib import Path

_CTL_KERN, _KERN_PROCARGS2 = 1, 49


def _darwin(pid: int) -> tuple[list[bytes], list[bytes]]:
    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    mib = (ctypes.c_int * 3)(_CTL_KERN, _KERN_PROCARGS2, pid)
    size = ctypes.c_size_t(0)
    if libc.sysctl(mib, 3, None, ctypes.byref(size), None, 0) != 0:
        return [], []
    buf = ctypes.create_string_buffer(size.value)
    if libc.sysctl(mib, 3, buf, ctypes.byref(size), None, 0) != 0:
        return [], []

    raw = buf.raw[: size.value]
    argc = struct.unpack_from("i", raw)[0]
    # After argc: the executable path, NUL padding, then argc NUL-terminated arguments, and the
    # environment up to an empty string. macOS leaves out that of a binary it protects.
    rest = raw[4:].split(b"\0", 1)[1].lstrip(b"\0").split(b"\0")
    return rest[:argc], list(itertools.takewhile(bool, rest[argc:]))


def _proc(pid: int, file: str) -> list[bytes]:
    try:
        return [entry for entry in Path(f"/proc/{pid}/{file}").read_bytes().split(b"\0") if entry]
    except OSError:
        return []


def argv(pid: int) -> list[str]:
    """[] when the process is gone or not ours to read."""
    found = _darwin(pid)[0] if sys.platform == "darwin" else _proc(pid, "cmdline")
    return [each.decode(errors="replace") for each in found]


def environment(pid: int) -> dict[str, str]:
    """The environment *pid* was started with. {} when it is gone or not ours to read."""
    found = _darwin(pid)[1] if sys.platform == "darwin" else _proc(pid, "environ")
    pairs = (os.fsdecode(each).partition("=") for each in found)
    return {name: value for name, equals, value in pairs if equals}
