"""Resolve a lemon and its session layout without starting either."""

import dataclasses
import shlex
from collections import abc

from .. import launch_config
from ..config import TmuxSessionConfig
from . import command, harness_launches
from .model_choice import NO_CHOICE, Choice


@dataclasses.dataclass(frozen=True)
class Resolved:
    lemon: str
    shape: str
    windows: tuple[str, ...]
    lemon_window: int
    harness: str = ""
    """The harness its preset says its `command` starts; "" to go by the program."""

    @property
    def line(self) -> str:
        return self.windows[self.lemon_window]

    def session_config(self, config: TmuxSessionConfig, name: str) -> TmuxSessionConfig:
        return dataclasses.replace(
            config,
            templates={**config.templates, name: list(self.windows)},
            harness_window=self.lemon_window,
            resume_window=self.lemon_window
            if self.shape in config.shapes
            else config.resume_window,
            launch=launch_config.Settings(),
        )


def configured(config: TmuxSessionConfig) -> bool:
    """Whether the config names any lemon or layout, so nothing built in applies."""
    chosen = config.launch
    return bool(config.templates or chosen.presets or chosen.default or chosen.shape)


def _program_line(program: str, args: abc.Sequence[str], choice: Choice, harness: str = "") -> str:
    chosen = harness_launches.chosen(program, args, choice, harness)
    return shlex.join([program, *chosen])


def resolve(
    config: TmuxSessionConfig,
    harness: str = "default",
    preset: str = "",
    shape: str = "",
    extra: abc.Sequence[str] = (),
    choice: Choice = NO_CHOICE,
) -> Resolved:
    selected = preset or (config.launch.default if harness == "default" else "") or harness
    legacy = config.get_template(selected)
    if (
        (preset or (harness == "default" and config.launch.default))
        and selected not in config.launch.presets
        and legacy is None
    ):
        raise ValueError(f"No lemon preset {selected!r} in config")

    # Old --harness names take precedence over presets with the same name.
    named_preset = bool(preset or (harness == "default" and config.launch.default))
    legacy_selected = legacy is not None and not (
        named_preset and selected in config.launch.presets
    )
    stated = ""
    if legacy_selected:
        if any(choice):
            raise ValueError(
                f"{selected!r} is a tmux-session template, a shell command lemonaid can't set a "
                "model or effort in; use a [launch.presets] entry, or pass its flags after --"
            )
        if not legacy:
            raise ValueError(f"No tmux-session template {selected!r} in config")
        line = legacy[command.template_window(config, legacy)]
    elif selected in config.launch.presets:
        entry = config.launch.presets[selected]
        stated = harness_launches.named(entry.harness).name if entry.command else ""
        line = _program_line(entry.program, entry.args, choice, stated)
    elif selected == "default":
        if shape or config.launch.shape:
            line = ""
        elif configured(config):
            raise ValueError(
                "No default lemon in config: set `default` under [launch] to a preset's name, "
                "or pass --preset"
            )
        else:
            line = _program_line(launch_config.BUILT_IN.program, (), choice)
    else:
        line = _program_line(selected, (), choice)

    shape_name = shape or config.launch.shape
    if shape_name:
        if shape_name in config.shapes:
            layout = config.shapes[shape_name]
            windows, index = list(layout.windows), layout.lemon_window
        elif template := config.get_template(shape_name):
            windows, index = list(template), command.template_window(config, template)
        else:
            raise ValueError(f"No session shape {shape_name!r} in config")
    else:
        template = legacy if legacy_selected else config.get_template("default")
        windows = list(template) if template else [""]
        index = command.template_window(config, windows)
        shape_name = (
            f"template:{selected if legacy_selected else 'default'}" if template else "shell"
        )

    if (extra or any(choice)) and not line.strip():
        raise ValueError("Extra lemon arguments need a preset or harness command")

    windows[index] = " ".join(part for part in (line, shlex.join(extra)) if part)
    return Resolved(selected, shape_name, tuple(windows), index, stated)


def entries(config: TmuxSessionConfig) -> list[dict]:
    return [
        {
            "name": name,
            "harness": preset.harness,
            **({"command": preset.command} if preset.command else {}),
            "args": list(preset.args),
            "description": preset.description,
            "tags": list(preset.tags),
            "legacy": False,
        }
        for name, preset in sorted(config.launch.presets.items())
    ] + [
        {
            "name": name,
            "command": windows[command.template_window(config, windows)],
            "description": "Legacy session template",
            "tags": [],
            "legacy": True,
        }
        for name, windows in sorted(config.templates.items())
        if windows
    ]
