"""The launch flags a resumed lemon keeps, such as the model and effort it was started with.

A harness resumed from its session alone starts on its default model, so a lemon
started on a small model would come back on a larger one. lemonaid records each
harness's argv when it starts (`launch.restart.native`), and restore puts these
flags back on the resume line.
"""

from collections import abc
from pathlib import Path

from ..harness.resume_line import ResumeLine


def flags(harness: ResumeLine, argv: abc.Sequence[str]) -> list[str]:
    """The flags in a harness's own *argv* that restore carries, as `--flag value` pairs."""
    carried: list[str] = []
    for i, arg in enumerate(argv[1:], start=1):
        flag, joined, value = arg.partition("=")
        if joined and flag.startswith("--") and harness.carries(flag, value):
            carried += [flag, value]
        elif i + 1 < len(argv) and harness.carries(arg, argv[i + 1]):
            carried += [arg, argv[i + 1]]
    return carried


def _harness_at(argv: abc.Sequence[str], harness: str) -> int | None:
    """Where the harness's own name is in a resume line, as `claude` in `lemonaid claude ...`."""
    return next((i for i, arg in enumerate(argv) if Path(arg).name == harness), None)


def apply(harness: ResumeLine, argv: abc.Sequence[str], carried: abc.Sequence[str]) -> list[str]:
    """*argv*, a resume line, with *carried* flags it doesn't already set."""
    found = flags(harness, argv)
    present = {harness.carries(f, v) for f, v in zip(found[::2], found[1::2], strict=True)}
    missing = [
        part
        for flag, value in zip(carried[::2], carried[1::2], strict=True)
        if harness.carries(flag, value) not in present
        for part in (flag, value)
    ]
    argv = harness.clear(argv, missing)
    at = _harness_at(argv, harness.name)
    if not missing or at is None:
        return list(argv)

    return harness.insert(argv[: at + 1], missing, argv[at + 1 :])


def server(harness: ResumeLine, argv: abc.Sequence[str]) -> list[str]:
    """The flag and address in the *argv* of a lemon that runs on its harness's shared server,
    which every resume of it keeps, whatever other flags it carries; [] for any other."""
    found = flags(harness, argv)
    return next(
        (
            [flag, value]
            for flag, value in zip(found[::2], found[1::2], strict=True)
            if flag == harness.server_flag
        ),
        [],
    )
