"""How a Codex thread is resumed by command line.

A lemon on the shared daemon (`--remote`) must come back there: the daemon still holds its
thread, and a `--no-daemon` resume would be refused it. Its `--remote` replaces a resume
line's `--no-daemon`.
"""

from collections import abc
from pathlib import Path

from ...resume_directory import surviving_directory
from ..resume_line import ResumeLine

_SERVER = "--remote"
_KEYS = frozenset({"model", "model_reasoning_effort"})  # the only `-c key=value` ones carried


def _in_directory(cwd: str, argv: list[str]) -> tuple[str, list[str]]:
    """Codex asks which directory to use when the session last worked somewhere else, as a
    moved lemon did, unless the command names one."""
    for index, argument in enumerate(argv):
        if argument in {"--cd", "-C"} and index + 1 < len(argv):
            directory = surviving_directory(str(Path(cwd) / Path(argv[index + 1]).expanduser()))
            return directory, [*argv[: index + 1], directory, *argv[index + 2 :]]

        prefix = next(
            (
                prefix
                for prefix in ("--cd=", "-C=", "-C")
                if argument.startswith(prefix) and len(argument) > len(prefix)
            ),
            "",
        )
        if prefix:
            directory = surviving_directory(
                str(Path(cwd) / Path(argument[len(prefix) :]).expanduser())
            )
            return directory, [*argv[:index], f"{prefix}{directory}", *argv[index + 1 :]]

    return cwd, [*argv, "--cd", cwd]


def _carries(flag: str, value: str) -> str:
    if flag in ("-c", "--config"):
        key = value.partition("=")[0].strip()
        return key if key in _KEYS else ""

    if flag in ("-m", "--model"):
        return "--model"

    return flag if flag == _SERVER else ""


def _clear(argv: abc.Sequence[str], added: abc.Sequence[str]) -> list[str]:
    return [arg for arg in argv if arg != "--no-daemon"] if _SERVER in added else list(argv)


RESUME = ResumeLine(
    "codex",
    "codex resume {session_id}",
    outlives_directory=True,
    in_directory=_in_directory,
    takes_prompt=True,
    carries=_carries,
    server_flag=_SERVER,
    clear=_clear,
)
