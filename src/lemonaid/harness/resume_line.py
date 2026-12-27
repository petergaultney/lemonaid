"""What resuming a harness's session by command line takes of it."""

import dataclasses
from collections import abc


def _in_the_shells(cwd: str, argv: list[str]) -> tuple[str, list[str]]:
    return cwd, argv


def _not_carried(flag: str, value: str) -> str:
    return ""


def _as_configured(argv: abc.Sequence[str], added: abc.Sequence[str]) -> list[str]:
    return list(argv)


def _after_program(
    head: abc.Sequence[str], added: abc.Sequence[str], rest: abc.Sequence[str]
) -> list[str]:
    return [*head, *added, *rest]


@dataclasses.dataclass(frozen=True)
class ResumeLine:
    name: str
    command: str = ""
    """The resume command unless the user configured one, a template of a row's metadata."""
    outlives_directory: bool = False
    """It can resume a session whose directory is gone, in a surviving parent."""
    in_directory: abc.Callable[[str, list[str]], tuple[str, list[str]]] = _in_the_shells
    """The directory and argv that resume in a directory without the harness asking about it."""
    takes_prompt: bool = False
    """Its resume command takes a first prompt as its last argument."""
    carries: abc.Callable[[str, str], str] = _not_carried
    """What a (flag, value) of an earlier launch sets, if a resume keeps it, else ""."""
    server_flag: str = ""
    """The carried flag naming the shared server a session runs on, which every resume keeps."""
    clear: abc.Callable[[abc.Sequence[str], abc.Sequence[str]], list[str]] = _as_configured
    """A resume argv without what the flags about to be added to it replace."""
    insert: abc.Callable[[abc.Sequence[str], abc.Sequence[str], abc.Sequence[str]], list[str]] = (
        _after_program
    )
    """An argv from its words up to the harness's name, the flags to add, and its other words."""
