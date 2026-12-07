"""Deterministic color formatting for tmux window/tab titles.

Generates tmux-format colored output based on directory names,
using a hash to pick from a color palette for visual distinction.

## tmux Configuration

The scout host's label client and `lemonaid-tmux-window-status` both take
`#{pane_path}` (from OSC 7) and `#{pane_current_path}` (from process cwd).
They prefer `pane_path` when it has a value. tmux reads OSC 7 from a pane
without extra tmux settings.

In a `#()` window-status-format, quote every argument, so that an empty
pane_path does not shift the later ones:

    #(lemonaid-tmux-window-status ''#{q:pane_path}'' ''#{q:pane_current_path}'' ''#{q:pane_current_command}'' ''#{q:pane_title}'' ''#{q:window_active}'' ''#{q:pane_pid}'')

For session name with inverted colors:

    set -g status-left '#(lemonaid-tmux-session-name "#{session_name}")'

## Shell Setup

OSC 7 is optional. Without it, the label client shows a `cd` within about a
second. A `#()` config shows a `cd` at the next status redraw, up to
`status-interval` later. tmux redraws the status line when it reads OSC 7.

For OSC 7, a shell prints a plain sequence before every prompt. tmux does not
read a sequence in a passthrough wrapper (`\\ePtmux;...`). See docs/tmux.md
for shell snippets.

The escape sequence format is: \\033]7;file://HOSTNAME/PATH\\033\\\\
See: https://github.com/tmux/tmux/issues/3098
"""

import os
import re
import subprocess
import sys
from collections.abc import Callable, Collection
from urllib.parse import unquote

from . import palette
from .config import load_config

# Special overrides for known directory names
DIR_COLORS: dict[str, str] = {
    "apps": "#00FFFF",  # Cyan
    "libs": "#F1FA8C",  # Yellow
    "mops": "#50FA7B",  # Green
}

# Special colors for known processes
PROCESS_COLORS: dict[str, str] = {
    "codex": "#26A34A",  # Medium green (darker than Claude)
    "emacs": "#FFB86C",  # Orange
    "emacsclient": "#E0922D",  # Darker orange
    "git": "#BB55FF",  # Purple
    "python": "#F1FA8C",  # Yellow
    "python3": "#F1FA8C",
    "node": "#50FA7B",  # Green
    "npm": "#50FA7B",
    "claude": "#50FA7B",  # Green
    "opencode": "#7DCFFF",  # Sky blue
}

ACTIVE_PROCESS_COLORS: dict[str, str] = {
    "codex": "#2FBF5A",  # Brighter for current window, still darker than Claude
    "opencode": "#9AEDFE",  # Brighter sky blue
}

# Shells/wrappers that shouldn't be shown (just show directory instead)
HIDDEN_PROCESSES: set[str] = {
    "xonsh",
    "bash",
    "zsh",
    "fish",
    "sh",
    "starship",
    "mise",
}

# Standalone apps that should show ONLY the process name (no directory)
# These are apps where the launch directory isn't meaningful
STANDALONE_PROCESSES: set[str] = {
    "claude",
    "codex",
    "opencode",
    "emacs",
    "emacsclient",
    "lma",
    "vim",
    "nvim",
    "htop",
    "top",
}

# Interpreters where we prefer pane_title over the interpreter name.
# Exact names checked first; _INTERPRETER_RE covers versioned variants (python3.14, etc.)
INTERPRETER_PROCESSES: set[str] = {
    "python",
    "python3",
    "node",
    "ruby",
    "perl",
}
_INTERPRETER_RE = re.compile(r"^(?:python\d+(?:\.\d+)?|node\d+(?:\.\d+)?)$")

# Interpreters that commonly act as interactive shells (e.g. python -> xonsh/ipython).
# When these have no meaningful title, treat them as shell windows.
# Non-Python interpreters (node, ruby, perl) are almost always running apps.
_SHELL_INTERPRETERS_RE = re.compile(r"^python\d*(?:\.\d+)?$")

_NODE_APP_NAMES = {"codex", "opencode"}

# Harnesses whose inbox row records the tmux pane they run in, so a tab can show their lemon.
_PANE_RECORDING_HARNESSES = ("claude", "codex")

_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


def _normalize_claude(process: str) -> str:
    """Claude Code, whose process is named for its version (`2.1.12`) or `claude.exe`, as
    `claude`; any other *process* unchanged."""
    return "claude" if process == "claude.exe" or _VERSION_RE.match(process) else process


def _lemon_label(labeller: Callable[[str], str | None] | None, process: str | None) -> str | None:
    """The whole tab label *labeller* gives for *process*, when that is a harness that
    records its pane.

    A lemon that crashed can keep its inbox row while its pane shows a shell, so its
    label is used only while its harness runs.
    """
    if labeller and process in _PANE_RECORDING_HARNESSES:
        return labeller(process)
    return None


def _detect_named_app(pane_pid: str, names: Collection[str]) -> str | None:
    """Check if a pane is running one of the named entrypoints.

    The pane PID belongs to its shell. Its foreground child retains the
    console-script name even when a launcher such as mise or uv sits between
    the shell and the eventual interpreter.
    """
    try:
        result = subprocess.run(
            ["pgrep", "-lfa", "-P", pane_pid],
            capture_output=True,
            text=True,
            timeout=1,
        )
        for line in result.stdout.splitlines():
            for name in names:
                if re.search(rf"(?:^|[/\s]){re.escape(name)}(?:\s|$)", line):
                    return name
    except (subprocess.TimeoutExpired, OSError):
        pass
    return None


def _plain_path(path: str) -> str:
    """The decoded path of an OSC 7 `file://host/path` URL, or *path* unchanged.

    OSC 7 sends a URL, so shells such as oh-my-zsh and xonsh percent-encode its path.
    `#{pane_current_path}` comes from the operating system as a plain path, so a `%` in
    it, or in an OSC 7 path sent without `file://`, is part of a directory name.
    """
    if not path.startswith("file://"):
        return path

    host, slash, rest = path.removeprefix("file://").partition("/")  # e.g. MBP-0097.local
    return unquote(slash + rest) if slash else host


def get_color(name: str) -> str:
    """Get a deterministic color for a directory/file name."""
    return DIR_COLORS.get(name, palette.color_for(name))


def format_path(path: str) -> str:
    """Format a plain path with tmux color codes.

    Returns:
        Tmux-formatted string with color codes like #[fg=#FF5555]
    """
    # Replace $HOME with ~
    home = os.environ.get("HOME", "")
    if home and path.startswith(home):
        path = "~" + path[len(home) :]

    # Get path components
    parts = [p for p in path.split("/") if p]

    # Show just the last directory (or ~ for home)
    if not parts:
        return "/"

    # If we're exactly at ~, show ~
    if path == "~" or path == "~/":
        display = "~"
    # If it's a root-level directory (like /tmp), keep the leading slash
    elif len(parts) == 1 and path.startswith("/"):
        display = "/" + parts[0]
    else:
        display = parts[-1]

    color = get_color(display)
    return f"#[fg={color}]{display}#[fg=default]"


def extract_app_from_title(
    title: str | None, path: str, named_processes: Collection[str] = ()
) -> str | None:
    """Extract a meaningful app name from the pane title.

    Many shells/prompts set titles like "app - hostname" or "app user@host path".
    We try to extract just the app name from the beginning.

    Returns None if no meaningful app name found.
    """
    if not title or not title.strip():
        return None

    # Shells and terminal apps conventionally put the running command before
    # " | ". Lemon harnesses use the same title field for task descriptions,
    # so only trust that prefix when it is a single command-like token.
    title = title.strip()
    prefix = title.split(" | ", 1)[0].strip()
    if len(prefix.split()) != 1:
        return None
    first_word = prefix

    if not first_word:
        return None

    # A configured name is authoritative even when it is also the directory
    # basename, which is otherwise indistinguishable from a generic shell title.
    if first_word in named_processes:
        return first_word

    # Skip if it looks like a path
    if first_word.startswith("/") or first_word.startswith("~"):
        return None

    # Skip if it looks like a hostname or user@host
    if "@" in first_word:
        return None

    # Skip if it matches common shell defaults
    if first_word in {"bash", "zsh", "fish", "xonsh", "-bash", "-zsh", "sh"}:
        return None

    # Skip if it's the same as the last path component (common default)
    path_parts = [p for p in path.split("/") if p]
    if path_parts and first_word == path_parts[-1]:
        return None

    return first_word


def _get_process_color(process: str, active: bool) -> str:
    if active:
        return ACTIVE_PROCESS_COLORS.get(process, PROCESS_COLORS.get(process, get_color(process)))
    return PROCESS_COLORS.get(process, get_color(process))


def format_process(process: str, active: bool) -> str | None:
    """Format a process name with tmux color codes.

    Returns None if the process should be hidden (shells, wrappers).
    """
    if not process or process in HIDDEN_PROCESSES:
        return None

    process = _normalize_claude(process)
    color = _get_process_color(process, active)
    return f"#[fg={color}]{process}#[fg=default]"


def format_window(
    path: str,
    process: str | None = None,
    title: str | None = None,
    active: bool = False,
    pane_pid: str | None = None,
    named_processes: Collection[str] = (),
    labeller: Callable[[str], str | None] | None = None,
) -> str:
    """A window's tab label. When the active pane runs Claude or Codex, *labeller*, given
    that harness's name, can supply the whole label; when it gives None, or there is none,
    the label is the usual one."""
    named_processes = frozenset(named_processes)
    path = _plain_path(path)

    if process:
        process = _normalize_claude(process)

    is_interpreter = process in INTERPRETER_PROCESSES or bool(
        process and _INTERPRETER_RE.match(process)
    )

    # Look through an interpreter's command line before title extraction. Some
    # apps leave the shell's generic title in place, so the title has no name to
    # recover even though the Python/Node entrypoint does.
    detectable_apps = set(named_processes)
    if process and (process.startswith("node") or _SHELL_INTERPRETERS_RE.match(process)):
        detectable_apps.update(_NODE_APP_NAMES)
    if pane_pid and detectable_apps:
        detected = _detect_named_app(pane_pid, detectable_apps)
        if detected:
            process = detected

    if label := _lemon_label(labeller, process):
        return label

    # Standalone apps: show ONLY the process name, no directory
    if process in STANDALONE_PROCESSES or process in named_processes:
        color = _get_process_color(process, active)
        return f"#[fg={color}]{process}#[fg=default]"

    # Check if this is a shell window (process will be hidden)
    is_shell = process in HIDDEN_PROCESSES

    formatted_path = format_path(path)

    # If we have a meaningful title and process is an interpreter, prefer title
    if is_interpreter:
        app_name = extract_app_from_title(title, path, named_processes)
        if app_name:
            process = app_name
            if label := _lemon_label(labeller, process):
                return label
            if process in STANDALONE_PROCESSES or process in named_processes:
                color = _get_process_color(process, active)
                return f"#[fg={color}]{process}#[fg=default]"
        else:
            if process and _SHELL_INTERPRETERS_RE.match(process):
                is_shell = True
                process = None

    formatted_process = format_process(process, active) if process else None

    if formatted_process:
        return f"{formatted_process}: {formatted_path}"

    # Shell windows get a $ prefix
    if is_shell:
        return f"${formatted_path}"
    return formatted_path


# Session name background color - a nice dark purplish blue
SESSION_BG_COLOR = "#5865F2"  # Discord-like purple/blue


def format_session(name: str) -> str:
    """Format a session name with inverted colors (colored background).

    Args:
        name: The tmux session name

    Returns:
        Tmux-formatted string with dark purple/blue background and white text
    """
    return f"#[bg={SESSION_BG_COLOR},fg=#FFFFFF,bold] {name} #[default]"


def main() -> None:
    """CLI entry point for window status formatting.

    Usage: lemonaid-tmux-window-status <pane_path> <pane_current_path>
           [process] [title] [active] [pane_pid]

    pane_path: from OSC 7 (empty until a program in the pane prints OSC 7)
    pane_current_path: from the cwd of the foreground process in the pane

    Prefers pane_path (OSC 7) when available, falls back to pane_current_path.
    Without OSC 7, a cd shows at the next status redraw, not at once.
    """
    if len(sys.argv) > 2:
        pane_path = sys.argv[1]
        pane_current_path = sys.argv[2]
        process = sys.argv[3] if len(sys.argv) > 3 else None
        title = sys.argv[4] if len(sys.argv) > 4 else None
        active_flag = sys.argv[5] if len(sys.argv) > 5 else "0"
        active = active_flag == "1"
        pane_pid = sys.argv[6] if len(sys.argv) > 6 else None
        named_processes = load_config().tmux_window.named_processes

        # Prefer OSC 7 path when available
        path = pane_path if pane_path else pane_current_path

        print(
            format_window(
                path,
                process,
                title,
                active,
                pane_pid,
                named_processes=named_processes,
            )
        )
    else:
        print(
            "Usage: lemonaid-tmux-window-status <pane_path> <pane_current_path> "
            "[process] [title] [active] [pane_pid]",
            file=sys.stderr,
        )
        sys.exit(1)


def session_main() -> None:
    """CLI entry point for session name formatting.

    Usage: lemonaid-tmux-session-name <session_name>

    Returns the session name with inverted colors (colored background, black text).
    """
    if len(sys.argv) > 1:
        session_name = sys.argv[1]
        print(format_session(session_name))
    else:
        print("Usage: lemonaid-tmux-session-name <session_name>", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
