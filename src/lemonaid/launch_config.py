"""Independent session shapes and named lemon commands."""

import typing as ty
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Shape:
    windows: tuple[str, ...]
    lemon_window: int = 0


@dataclass(frozen=True)
class Preset:
    harness: str
    args: tuple[str, ...] = ()
    description: str = ""
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Settings:
    default: str = ""
    shape: str = ""
    presets: dict[str, Preset] = field(default_factory=dict)
    aliases: dict[str, str] = field(default_factory=dict)


BUILT_IN = Preset("claude")
# What starts when the config names no preset or template at all.

_ALIASABLE = ("claude", "codex")
_RESERVED = (*_ALIASABLE, "openclaw")


def _strings(value: object, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{label} must be an array of strings")

    return tuple(value)


def _string(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")

    return value


def _table(value: object, label: str) -> dict[str, ty.Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a table")

    return value


def parse_shapes(raw: object) -> dict[str, Shape]:
    shapes = {}
    for name, entry in _table(raw, "[tmux-session.shapes]").items():
        label = f"[tmux-session.shapes.{name}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{label} must be a table")
        windows = _strings(entry.get("windows"), f"{label} windows")
        index = entry.get("lemon_window", 0)
        if type(index) is not int or not 0 <= index < len(windows):
            raise ValueError(f"{label} lemon_window must index a nonempty windows array")
        shapes[name] = Shape(windows, index)

    return shapes


def _aliases(raw: object) -> dict[str, str]:
    aliases = {}
    for name, harness in _table(raw, "[launch.aliases]").items():
        label = f"[launch.aliases] {name}"
        if "/" in name or not name.strip():
            raise ValueError(f"{label} must name a program on PATH")
        if name in _RESERVED:
            raise ValueError(f"{label} names a harness; an alias must name another program")
        if _string(harness, label) not in _ALIASABLE:
            raise ValueError(f"{label} must be one of: {', '.join(_ALIASABLE)}")
        aliases[name] = harness

    return aliases


def parse(raw: object) -> Settings:
    raw = _table(raw, "[launch]")
    presets = {}
    for name, entry in _table(raw.get("presets", {}), "[launch.presets]").items():
        label = f"[launch.presets.{name}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{label} must be a table")
        harness = _string(entry.get("harness"), f"{label} harness")
        if not harness.strip():
            raise ValueError(f"{label} harness must name an executable")
        presets[name] = Preset(
            harness,
            _strings(entry.get("args", []), f"{label} args"),
            _string(entry.get("description", ""), f"{label} description"),
            _strings(entry.get("tags", []), f"{label} tags"),
        )

    return Settings(
        _string(raw.get("default", ""), "[launch] default"),
        _string(raw.get("shape", ""), "[launch] shape"),
        presets,
        _aliases(raw.get("aliases", {})),
    )
