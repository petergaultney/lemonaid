"""The model and effort one launch asks for, in place of the ones its preset passes."""

import typing as ty
from collections import abc


class Choice(ty.NamedTuple):
    """What a launch asks for; "" leaves the preset's own, or the harness's default."""

    model: str = ""
    effort: str = ""


NO_CHOICE = Choice()


class Setting(ty.NamedTuple):
    """How a harness takes one setting on its command line."""

    write: abc.Callable[[str], list[str]]
    flags: frozenset[str] = frozenset()  # every spelling of its own flag
    config_flags: frozenset[str] = frozenset()  # flags whose value is `key=value`
    config_key: str = ""


def _value(words: abc.Sequence[str], at: int, flags: abc.Set[str]) -> tuple[str, int] | None:
    """The value of the one of *flags* at *at* in *words*, and how many words both take;
    None when none of them is there."""
    word = words[at]
    if word in flags:
        return (words[at + 1] if at + 1 < len(words) else ""), 2

    flag, joined, value = word.partition("=")
    if joined and flag in flags:
        return value, 1

    short = word[:2]
    return (word[2:], 1) if short in flags and not word.startswith("--") else None


def _without(args: abc.Sequence[str], setting: Setting) -> list[str]:
    kept: list[str] = []
    at = 0
    while at < len(args) and args[at] != "--":
        own = _value(args, at, setting.flags)
        config = _value(args, at, setting.config_flags)
        if own:
            at += own[1]
        elif config and config[0].partition("=")[0].strip() == setting.config_key:
            at += config[1]
        else:
            kept.append(args[at])
            at += 1

    return [*kept, *args[at:]]


def applied(args: abc.Sequence[str], setting: Setting, value: str) -> list[str]:
    """*args* with *setting* as *value* in place of any it has: Codex refuses a repeated
    `--model`."""
    return [*setting.write(value), *_without(args, setting)] if value else list(args)
