"""The shell line that starts a lemon: a template's harness command, set up to start unattended."""

import shlex
from collections import abc
from pathlib import Path

from ..config import TmuxSessionConfig
from ..front_end.tmux import navigation
from ..inbox import db
from . import harness_launches
from .harness_launch import Line, Setup

PROMPT_VARIABLE = "LEMONAID_PROMPT"


def template_window(config: TmuxSessionConfig, windows: list[str]) -> int:
    """The 0-based position in *windows* of the template's harness window."""
    configured = config.resume_window if config.harness_window is None else config.harness_window
    return max(0, min(configured, len(windows) - 1))


def writable_roots(config: TmuxSessionConfig) -> list[Path]:
    """What a sandboxed lemon needs to write for `lemonaid tell` and brief
    commands: the inbox database's directory and the state directory, plus the
    configured `codex_writable_roots`."""
    return [db.get_db_path().parent, navigation.get_state_path(), *config.codex_writable_roots]


def passes(line: str, flag: str) -> bool:
    """Whether *line* passes *flag*, alone or as `flag=value`."""
    try:
        words = shlex.split(line)
    except ValueError:
        return False

    return any(w == flag or w.startswith(f"{flag}=") for w in words)


def _is_simple(line: str) -> bool:
    """Whether *line* is one command, with no operator or newline joining or redirecting it."""
    lexer = shlex.shlex(line.strip(), posix=True, punctuation_chars=True)
    return "\n" not in line.strip() and not any(set(token) <= set("();<>|&") for token in lexer)


def prompt_separator(line: str, directory: Path, harness: str = "") -> str:
    """What goes between *line* and a prompt appended to it, with a trailing space, or "".
    Only a line that is one command and doesn't have it yet needs it."""
    separator = harness_launches.starting(line, directory, harness).prompt_separator
    return f"{separator} " if separator and _is_simple(line) and not passes(line, separator) else ""


def harness_line(
    line: str,
    directory: Path,
    prompt: str = "",
    writable: abc.Iterable[Path] = (),
    title: str = "",
    docs_flags: abc.Sequence[str] = (),
    harness: str = "",
) -> tuple[str, dict[str, str]]:
    """*line* with the flags its harness needs to start in *directory*, and the
    environment the line's shell must be started with.

    The line is typed into the user's shell, whose quoting rules lemonaid doesn't
    know, so the prompt goes through the environment: `"$VAR"` is one word to a
    POSIX shell, fish, and xonsh alike, whatever the prompt contains.

    The harness decides what it takes of *writable* (directories a sandbox must let it write),
    *title* and *docs_flags* (`HarnessLaunch.set_up`). *harness* is the one the line's preset
    says it starts, or "" to go by its program.
    """
    own_program = shlex.split(line)[0] if harness else ""
    line = harness_launches.under(line, harness)
    lexer = shlex.shlex(line.strip(), posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    program = lexer.get_token() or ""
    parts = Line(line, line.strip()[: lexer.instream.tell()].rstrip(), lexer.instream.read())
    line = harness_launches.running(program, directory).set_up(
        parts, Setup(directory, title, docs_flags, tuple(writable))
    )
    line = harness_launches.under(line, own_program)
    if not prompt:
        return line, {}

    # The shell expands the argument before `env` drops the variable, so the
    # harness's own children never see it. A compound line (`a && b`) would only
    # have its first command wrapped, so it is left as is.
    wrapped = f"env -u {PROMPT_VARIABLE} {line}" if _is_simple(line) else line
    separator = prompt_separator(line, directory, harness)
    return f'{wrapped} {separator}"${PROMPT_VARIABLE}"', {PROMPT_VARIABLE: prompt}
