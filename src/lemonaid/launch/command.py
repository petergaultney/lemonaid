"""The shell line that starts a lemon: a template's harness command, set up to start unattended.

Codex asks whether to trust a directory it hasn't seen, and whether to update,
before it reads a prompt, and a prompt passed as an argument is lost behind
those dialogs. Both are answered with `-c` overrides rather than keystrokes;
nothing is written to Codex's own config.
"""

import json
import shlex
from collections import abc
from pathlib import Path

from ..config import TmuxSessionConfig
from ..front_end.tmux import navigation
from ..inbox import db
from . import codex_hosted, wrapper

PROMPT_VARIABLE = "LEMONAID_PROMPT"


def template_window(config: TmuxSessionConfig, windows: list[str]) -> int:
    """The 0-based position in *windows* of the template's harness window."""
    configured = config.resume_window if config.harness_window is None else config.harness_window
    return max(0, min(configured, len(windows) - 1))


def codex_writable_roots(config: TmuxSessionConfig) -> list[Path]:
    """What a sandboxed Codex lemon needs to write for `lemonaid tell` and brief
    commands: the inbox database's directory and the state directory, plus the
    configured `codex_writable_roots`."""
    return [db.get_db_path().parent, navigation.get_state_path(), *config.codex_writable_roots]


def codex_flags(trusted: Path | None, writable: abc.Iterable[Path]) -> list[str]:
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


def _is_codex(words: list[str]) -> bool:
    return bool(words) and Path(words[0]).name == "codex"


def is_claude(line: str, directory: Path) -> bool:
    """Whether *line*, run in *directory*, starts Claude Code, itself or through a script
    that becomes it."""
    try:
        return _is_claude(shlex.split(line)[:1], directory)
    except ValueError:
        return False


def passes(line: str, flag: str) -> bool:
    """Whether *line* passes *flag*, alone or as `flag=value`."""
    try:
        words = shlex.split(line)
    except ValueError:
        return False

    return any(w == flag or w.startswith(f"{flag}=") for w in words)


def _is_claude(words: list[str], directory: Path) -> bool:
    return bool(words) and (
        Path(words[0]).name == "claude" or wrapper.becomes(words[0], "claude", directory)
    )


def prompt_needs_separator(line: str, directory: Path) -> bool:
    """Whether a prompt appended to *line* needs `--` before it: *line* is one
    command, its program is Claude, and it passes no `--` yet. After `--`,
    Claude reads the prompt as the prompt, never as the value of a flag with an
    optional value before it."""
    return _is_simple(line) and is_claude(line, directory) and not passes(line, "--")


def _names_session(words: list[str]) -> bool:
    return any(w in ("-n", "--name") or w.startswith("--name=") for w in words)


def unclaimable(line: str) -> str:
    """Why a brief waiting on a window can't reach the lemon *line* starts, or "".

    A Codex on the shared app-server reports no pane, so no inbox row says it
    is the one in the window, unless lemonaid hosts it there (`codex_hosted.py`).
    """
    words = shlex.split(line)
    if _is_codex(words) and "--no-daemon" not in words and not codex_hosted.address(line):
        return (
            f"{line!r} runs Codex on the shared app-server, which can't be matched to its "
            "window to claim a brief; add --no-daemon to the template, or --remote unix:// "
            "to host it there"
        )

    return ""


def _is_simple(line: str) -> bool:
    """Whether *line* is one command, with no operator or newline joining or redirecting it."""
    lexer = shlex.shlex(line.strip(), posix=True, punctuation_chars=True)
    return "\n" not in line.strip() and not any(set(token) <= set("();<>|&") for token in lexer)


def harness_line(
    line: str,
    directory: Path,
    prompt: str = "",
    writable: abc.Iterable[Path] = (),
    title: str = "",
    claude_flags: abc.Sequence[str] = (),
) -> tuple[str, dict[str, str]]:
    """*line* with the flags its harness needs to start in *directory*, and the
    environment the line's shell must be started with.

    The line is typed into the user's shell, whose quoting rules lemonaid doesn't
    know, so the prompt goes through the environment: `"$VAR"` is one word to a
    POSIX shell, fish, and xonsh alike, whatever the prompt contains.

    A Codex line also gets *writable* as extra workspace-write sandbox roots; they
    have no effect under another sandbox mode. Codex refuses them on a terminal on the
    shared daemon, whose thread gets them from lemonaid instead (`codex_hosted.py`), and such
    a terminal ignores the folder trust given here, so it gets none.

    A Claude line gets *title* as `--name`, unless the line already names the
    session. Codex has no flag for it; its SessionStart hook names the thread.
    A Claude line also gets *claude_flags*, right after the program, and, on a
    one-command line that has no `--` yet, `--` before the prompt.
    """
    lexer = shlex.shlex(line.strip(), posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    program = lexer.get_token() or ""
    spelling = line.strip()[: lexer.instream.tell()].rstrip()
    rest = lexer.instream.read()
    claude = _is_claude([program], directory)
    if claude and claude_flags:
        rest = f"{shlex.join(claude_flags)} {rest}".strip()
        line = f"{spelling} {rest}"
    if title and claude and not _names_session(shlex.split(rest)):
        line = f"{spelling} --name {shlex.quote(title)} {rest}".strip()

    if _is_codex([program]):
        on_daemon = bool(codex_hosted.address(line))
        line = " ".join(
            [
                spelling,
                *(
                    shlex.quote(f)
                    for f in codex_flags(
                        None if on_daemon else directory, () if on_daemon else writable
                    )
                ),
                rest,
            ]
        ).strip()

    if not prompt:
        return line, {}

    # The shell expands the argument before `env` drops the variable, so the
    # harness's own children never see it. A compound line (`a && b`) would only
    # have its first command wrapped, so it is left as is.
    wrapped = f"env -u {PROMPT_VARIABLE} {line}" if _is_simple(line) else line
    separator = " --" if prompt_needs_separator(line, directory) else ""
    return f'{wrapped}{separator} "${PROMPT_VARIABLE}"', {PROMPT_VARIABLE: prompt}
