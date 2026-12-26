"""The harnesses whose processes lemonaid can recognize."""

import functools

from ..inbox.channel import full_channel_id
from .claude import program as claude
from .codex import program as codex
from .program import Program


def every() -> tuple[Program, ...]:
    return claude.PROGRAM, codex.PROGRAM


def named(harness: str) -> Program:
    return next(
        (each for each in every() if each.name == harness),
        Program(harness, functools.partial(full_channel_id, harness)),
    )


def of(channel: str) -> Program:
    return named(channel.partition(":")[0])


def is_harness(executable: str) -> bool:
    return any(each.runs(executable) for each in every())
