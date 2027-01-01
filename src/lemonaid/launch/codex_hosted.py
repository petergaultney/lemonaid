"""Starting a Codex lemon on Codex's shared daemon, so the Codex app can join its thread.

A launch line opts in with Codex's own `--remote unix://[PATH]`. Left to itself, such a
TUI would create its thread in the daemon, whose hooks carry no pane, so nothing could
tell which window the thread is in. Instead lemonaid creates the thread, records the
launch token against it, and the line resumes that thread by ID, so the terminal's own
command line names the thread it shows.

The daemon applies a thread's settings only when the thread starts; a terminal resuming
a thread the daemon already runs can't change them. So the line's flags go to the
daemon too, as `thread/start` params, and stay on the line for what the terminal itself
sends with each turn (model, effort and sandbox).
"""

import shlex
import tomllib
import typing as ty
from collections import abc
from pathlib import Path

from .. import launch_token, untracked
from ..brief.handoff import executable
from ..harness.codex import channels, daemon
from ..inbox import db
from . import alias

_SANDBOXES = {"-s", "--sandbox"}
_APPROVALS = {"-a", "--ask-for-approval"}
_MODELS = {"-m", "--model"}
_CONFIGS = {"-c", "--config"}
_FEATURES = {"--enable": True, "--disable": False}
_VALUED = _SANDBOXES | _APPROVALS | _MODELS | _CONFIGS | set(_FEATURES) | {"--remote"}
_UNLOAD_SECONDS = 120
_TERMINAL_ONLY = {"--no-alt-screen", "--remote"}  # flags only the terminal itself reads


HANDOFF_REFUSED = (
    "A handoff can't start its new lemon on Codex's shared daemon yet; hand off to a "
    "--no-daemon line, then move it with `lemonaid lemon restart --onto-daemon`"
)


def _pairs(words: abc.Sequence[str]) -> abc.Iterator[tuple[str, str]]:
    """(flag, value) for each flag after the program; a bare flag's value is ""."""
    rest = iter(words[1:])
    for word in rest:
        flag, joined, value = word.partition("=")
        if joined and flag in _VALUED:
            yield flag, value
        elif word in _VALUED:
            yield word, next(rest, "")
        else:
            yield word, ""


def _codex_at(words: abc.Sequence[str]) -> int | None:
    """Where Codex itself starts in a line's *words*, after any wrapper such as `env -u VAR`.

    An alias counts only at the program position. Otherwise the first word named `codex`
    counts, so wrappers that `executable.command_start` doesn't know, such as `nice`, work.
    """
    start = executable.command_start(words)
    if start is not None and alias.program_name(words[start]) == "codex":
        return start

    return next((i for i, word in enumerate(words) if Path(word).name == "codex"), None)


def address(line: str) -> str:
    """The `unix://` daemon address a Codex line's `--remote` names, or "". The line may
    start with a wrapper, as `env -u VAR codex ...`."""
    try:
        words = shlex.split(line)
    except ValueError:
        return ""

    start = _codex_at(words)
    if start is None:
        return ""

    found = next((value for flag, value in _pairs(words[start:]) if flag == "--remote"), "")
    return found if found.startswith(daemon.SCHEME) else ""


def _toml(value: str) -> ty.Any:
    """A `-c` value as Codex reads it: TOML, or the raw string when it isn't."""
    try:
        return tomllib.loads(f"value = {value}")["value"]
    except tomllib.TOMLDecodeError:
        return value


def start_params(words: abc.Sequence[str], directory: Path) -> dict[str, ty.Any]:
    """`thread/start` params setting what *words*, a Codex command line, sets.

    Raises ValueError for a flag or argument the daemon can't be given, rather than
    start a lemon without it.
    """
    config: dict[str, ty.Any] = {}
    params: dict[str, ty.Any] = {"cwd": str(directory)}
    for flag, value in _pairs(words):
        if flag in _CONFIGS:
            key, _, raw = value.partition("=")
            config[key.strip()] = _toml(raw.strip())
        elif flag in _MODELS:
            params["model"] = value
        elif flag in _SANDBOXES:
            params["sandbox"] = value
        elif flag in _APPROVALS:
            params["approvalPolicy"] = value
        elif flag in _FEATURES:
            config[f"features.{value}"] = _FEATURES[flag]
        elif flag == "--dangerously-bypass-approvals-and-sandbox":
            params |= {"sandbox": "danger-full-access", "approvalPolicy": "never"}
        elif flag not in _TERMINAL_ONLY:
            raise ValueError(
                f"{flag!r} can't be passed to a Codex thread on Codex's shared daemon; "
                "remove it from the lemon's line"
            )
    return {**params, **({"config": config} if config else {})}


def bind(
    line: str, flags: abc.Sequence[str], directory: Path, name: str, token: str, tracked: bool
) -> str:
    """*line*, a Codex line on the daemon, resuming a thread created for it there.

    *flags* are the ones `codex_launch` will add to the line; the thread gets
    them too. *name* is the thread's first name, until its SessionStart hook sets
    lemonaid's. Unless *tracked*, the thread's channel is marked untracked before its
    terminal starts: its hooks run in the daemon's environment, without the terminal's
    `LEMONAID_UNTRACKED`. Raises ValueError if the thread can't be created, or Codex's
    config doesn't trust *directory*.
    """
    words = shlex.split(line)
    codex = words[_codex_at(words) :]
    params = start_params([*codex, *flags], directory)
    try:
        thread, started = daemon.create_thread(address(line), params, name or directory.name)
    except (daemon.Unreachable, daemon.Untrusted) as error:
        raise ValueError(str(error)) from error

    # A sandbox the daemon chose goes on the line too: a terminal in a folder Codex saved
    # no trust for, as one outside any git repository, would send read-only with each turn.
    # Codex refuses it on a resume through any `--remote` address but bare `unix://`.
    add_sandbox = address(line) == daemon.SCHEME and "sandbox" not in params
    sandbox = started.get("sandbox", "") if add_sandbox else ""

    if token:
        launch_token.record(thread, token)
    if not tracked:
        with db.connect() as conn:
            untracked.mark(conn, channels.channel(thread))
    return shlex.join([*words, *(["--sandbox", sandbox] if sandbox else []), "resume", thread])


def _resumed(words: abc.Sequence[str]) -> tuple[list[str], str]:
    """The Codex command line in *words*, a typed resume line, up to its `resume`, and the
    thread it resumes; ([], "") when it resumes none."""
    start = _codex_at(words)
    if start is None or "resume" not in words[start:]:
        return [], ""

    at = words.index("resume", start)
    return list(words[start:at]), (words[at + 1] if at + 1 < len(words) else "")


def load(line: str, flags: abc.Sequence[str], directory: Path) -> None:
    """Load the thread *line* resumes on its daemon with the line's settings and *flags*
    (`codex_launch.flags`), before the terminal resumes it.

    A thread the daemon doesn't hold, as after the daemon restarted or for a lemon moving
    onto it, would otherwise start without the writable roots a terminal on the daemon
    can't pass. One the daemon already holds keeps its settings. Run it only once no other
    Codex process holds the thread: the daemon can't load a thread another one writes.
    Raises ValueError if the daemon can't load it, or Codex's config doesn't trust
    *directory*.
    """
    words, thread = _resumed(shlex.split(line))
    if not thread or not (where := address(shlex.join(words))):
        return

    try:
        daemon.resume_thread(
            where, {**start_params([*words, *flags], directory), "threadId": thread}
        )
    except (daemon.Unreachable, daemon.Untrusted) as error:
        raise ValueError(str(error)) from error


def released(line: str, channel: str) -> None:
    """Return once the daemon *line* names no longer holds *channel*'s thread. It lets a thread
    go about a minute after its last terminal leaves."""
    try:
        daemon.wait_unloaded(address(line), channels.thread(channel), _UNLOAD_SECONDS)
    except daemon.Unreachable as error:
        raise ValueError(str(error)) from error


def require_trust(line: str, directory: Path, interactive: bool) -> None:
    """Raise ValueError if *line* runs on the daemon and a terminal resuming a thread in
    *directory* there might stop at Codex's trust prompt (`daemon.require_trust`); check
    before stopping a lemon to resume it there."""
    if not (where := address(line)):
        return

    try:
        daemon.require_trust(where, str(directory), interactive)
    except (daemon.Unreachable, daemon.Untrusted) as error:
        raise ValueError(str(error)) from error
