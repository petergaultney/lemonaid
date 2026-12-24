"""Scripts that do some setup and then become a harness, such as one that patches Claude first."""

import re
import shutil
from pathlib import Path

from ..log import get_logger

_log = get_logger("launch.wrapper")

_SHELL = re.compile(rb"#!.*\b(?:sh|bash|dash|zsh)\b")


def _script(program: str, directory: Path) -> str:
    """The text of the shell script a shell in *directory* runs as *program*; "" for
    anything else."""
    path = directory / Path(program).expanduser() if "/" in program else program
    found = shutil.which(path)
    if not found:
        return ""

    try:
        with open(found, "rb") as file:
            first = file.readline(200)
            return (first + file.read()).decode(errors="replace") if _SHELL.match(first) else ""
    except OSError as e:
        _log.warning("could not read %s: %s", found, e)
        return ""


def becomes(program: str, harness: str, directory: Path) -> bool:
    """Whether *program*, run in *directory*, is a shell script whose last command is
    `exec <harness> "$@"`, and its only `exec`.

    Only a script that passes its arguments on unchanged counts: flags of its own could
    conflict with the ones lemonaid adds. A last line with a comment, an escape or single
    quotes before the `exec` doesn't count, since the `exec` might be text.
    """
    lines = [
        line
        for raw in _script(program, directory).splitlines()
        if (line := raw.strip()) and not line.startswith("#")
    ]
    if len(re.findall(r"\bexec\b", "\n".join(lines))) != 1:
        return False

    if len(lines) > 1 and lines[-2].endswith("\\"):
        return False

    return bool(
        re.fullmatch(
            r"""(?:(?:[^#'"\\`]|"[^"\\`]*")*[;&]\s*)?"""
            rf'exec\s+(?:[^\s"\'#]*/)?{re.escape(harness)}\s+"\$@"',
            lines[-1],
        )
    )
