"""How Codex is started in a terminal, on its own server or on its shared daemon.

Codex asks whether to trust a directory it hasn't seen, and whether to update,
before it reads a prompt, and a prompt passed as an argument is lost behind
those dialogs. Both are answered with `-c` overrides rather than keystrokes;
nothing is written to Codex's own config.
"""

import json
import shlex
from collections import abc
from pathlib import Path

from ..harness.codex import daemon
from . import codex_hosted
from .harness_launch import HarnessLaunch, Line, Setup, SharedServer
from .model_choice import Setting


def flags(trusted: Path | None, writable: abc.Iterable[Path]) -> list[str]:
    """*trusted* is the directory to trust for this launch alone, or None to leave trust
    to Codex, as on the shared daemon, which saves it when it starts a thread there."""
    roots = list(dict.fromkeys(str(r) for r in writable))
    return [
        *(
            [
                "-c",
                f"projects={{{json.dumps(str(trusted), ensure_ascii=False)}"
                '={trust_level="trusted"}}',
            ]
            if trusted
            else []
        ),
        "-c",
        "check_for_update_on_startup=false",
        *(
            [
                "-c",
                f"sandbox_workspace_write.writable_roots={json.dumps(roots, ensure_ascii=False)}",
            ]
            if roots
            else []
        ),
    ]


def _runs(program: str, directory: Path) -> bool:
    return Path(program).name == "codex"


def _set_up(line: Line, setup: Setup) -> str:
    """Codex refuses the writable roots on a terminal on the shared daemon, whose thread gets
    them from lemonaid instead (`codex_hosted.py`), and such a terminal ignores the folder
    trust given here, so it gets none. Under a sandbox mode other than workspace-write the
    roots have no effect. Codex has no flag for the title; its SessionStart hook names the
    thread."""
    on_daemon = bool(codex_hosted.address(line.text))
    return " ".join(
        [
            line.program,
            *(
                shlex.quote(f)
                for f in flags(
                    None if on_daemon else setup.directory, () if on_daemon else setup.writable
                )
            ),
            line.rest,
        ]
    ).strip()


def _unclaimable(line: str) -> str:
    """A Codex on the shared app-server reports no pane, so no inbox row says it
    is the one in the window, unless lemonaid hosts it there (`codex_hosted.py`).
    """
    words = shlex.split(line)
    if (
        words
        and Path(words[0]).name == "codex"
        and "--no-daemon" not in words
        and not codex_hosted.address(line)
    ):
        return (
            f"{line!r} runs Codex on the shared app-server, which can't be matched to its "
            "window to claim a brief; add --no-daemon to the template, or --remote unix:// "
            "to host it there"
        )

    return ""


def _dedicated(argv: abc.Sequence[str]) -> list[str]:
    return [argv[0], "--no-daemon", *argv[1:]] if _unclaimable(shlex.join(argv)) else list(argv)


def _bind(
    line: str,
    writable: abc.Sequence[Path],
    directory: Path,
    name: str,
    token: str,
    tracked: bool,
) -> str:
    return codex_hosted.bind(line, flags(None, writable), directory, name, token, tracked)


def _load(line: str, writable: abc.Sequence[Path], directory: Path) -> None:
    codex_hosted.load(line, flags(None, writable), directory)


_CONFIG_FLAGS = frozenset({"-c", "--config"})

LAUNCH = HarnessLaunch(
    "codex",
    _runs,
    _set_up,
    unclaimable=_unclaimable,
    dedicated=_dedicated,
    server=SharedServer(
        daemon.SCHEME,
        codex_hosted.HANDOFF_REFUSED,
        codex_hosted.address,
        _bind,
        _load,
        codex_hosted.released,
        codex_hosted.require_trust,
    ),
    model=Setting(
        lambda value: ["--model", value], frozenset({"-m", "--model"}), _CONFIG_FLAGS, "model"
    ),
    effort=Setting(
        lambda value: ["-c", f"model_reasoning_effort={json.dumps(value)}"],
        config_flags=_CONFIG_FLAGS,
        config_key="model_reasoning_effort",
    ),
)
