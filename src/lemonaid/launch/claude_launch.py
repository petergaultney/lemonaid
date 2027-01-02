"""How Claude Code is started in a terminal."""

import shlex
from pathlib import Path

from ..config import PlaceRoot
from ..harness.claude import trust
from . import wrapper
from .harness_launch import HarnessLaunch, Line, Setup
from .model_choice import Setting


def _runs(program: str, directory: Path) -> bool:
    return Path(program).name == "claude" or wrapper.becomes(program, "claude", directory)


def _names_session(words: list[str]) -> bool:
    return any(w in ("-n", "--name") or w.startswith("--name=") for w in words)


def _set_up(line: Line, setup: Setup) -> str:
    """The title becomes `--name`, unless the line already names the session, and the docs
    flags go right after the program."""
    text, rest = line.text, line.rest
    if setup.docs_flags:
        rest = f"{shlex.join(setup.docs_flags)} {rest}".strip()
        text = f"{line.program} {rest}"
    if setup.title and not _names_session(shlex.split(rest)):
        text = f"{line.program} --name {shlex.quote(setup.title)} {rest}".strip()
    return text


def _needs_trust(directory: Path, root: PlaceRoot | None) -> bool:
    if trust.trusted(directory, trust.config_file()):
        return False

    if root is None or not root.claude_trust:
        raise ValueError(
            f"Claude doesn't trust {directory} yet, so the resumed lemon would stop "
            "at its folder-trust prompt. Start Claude there once and accept the prompt, or set "
            "claude_trust on its places root, then move the lemon"
        )

    return True


def _grant_trust(directory: Path) -> None:
    trust.grant(directory, trust.config_file())


LAUNCH = HarnessLaunch(
    "claude",
    _runs,
    _set_up,
    prompt_separator="--",
    needs_trust=_needs_trust,
    grant_trust=_grant_trust,
    model=Setting(lambda value: ["--model", value], frozenset({"--model"})),
    effort=Setting(lambda value: ["--effort", value], frozenset({"--effort"})),
)
