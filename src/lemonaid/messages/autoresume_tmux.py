"""Bring back, through tmux, a lemon that won't read the message it was just sent.

Every command goes to the tmux server the lemon was recorded on: pane ids are
per server, so `%3` on the sender's server is some other pane.
"""

import subprocess
import time

from ..config import BackendConfig, Config
from ..front_end import composer, location, reach, tmux
from ..front_end.tmux import command, navigation, new_session, submit
from ..inbox import db
from ..launch import window
from ..lemon_watchers import owners
from ..log import get_logger
from ..restore import launch
from . import wake

_log = get_logger("messages.autoresume_tmux")

_SUBMIT_PAUSE_SECONDS = 1.0  # lets the composer take the typed text before Enter


def _tmux(row: db.Notification, *args: str) -> subprocess.CompletedProcess[str]:
    return tmux.run(args, row.metadata.get("tmux_socket"))


def pane_of(row: db.Notification) -> str:
    tty = str(row.metadata.get("tty") or "")
    if not tty:
        return ""

    try:
        _, pane = navigation.get_pane_for_tty(tty, row.metadata.get("tmux_socket"))
    except navigation.TmuxUnavailable:
        return ""

    return pane or ""


def screen(row: db.Notification) -> str | None:
    """What *row*'s pane shows now, styled, or None when its pane can't be found."""
    pane = pane_of(row)
    if not pane:
        return None

    captured = _tmux(row, "capture-pane", "-p", "-e", "-t", pane)
    return captured.stdout if captured.returncode == 0 else None


def press(row: db.Notification, pane: str, *keys: str) -> bool:
    """Send *keys*, as tmux names them, to *pane* on *row*'s server; whether tmux took them."""
    return _tmux(row, "send-keys", "-t", pane, *keys).returncode == 0


def type_text(row: db.Notification, pane: str, text: str) -> bool:
    """Type *text* into *pane* as it is, keys and all; whether tmux took it."""
    return press(row, pane, "-l", "--", command.literal(text))


def ready_for_input(screen: str) -> bool:
    """Whether the styled capture *screen* shows an empty composer and no dialog."""
    return not window.dialog_in(screen) and composer.draft(screen) == ""


def recreate(row: db.Notification, cwd: str, config: Config) -> tuple[str, str, str]:
    """Recreate *row*'s tmux session in *cwd* if it is gone: (what was done, why not, the
    pane held for the lemon).

    It gets the default layout's windows, with a shell in the lemon window. The caller
    passes that shell's pane to `start`, which resumes the lemon there. Without a default
    layout the session is one shell, no pane is held, and `start` resumes the lemon in a
    window of its own.
    """
    where = location.of(row.metadata, row.switch_source)
    name = where.workspace
    if where.front_end != "tmux" or not name:
        return "", "", ""

    if _tmux(row, "has-session", "-t", f"={name}").returncode == 0:
        return "", "", ""

    socket = row.metadata.get("tmux_socket")
    slot = new_session.lemon_slot(config.tmux_session)
    held = [] if slot is None else [new_session.Window(slot)]
    windows = sorted([*new_session.others(config.tmux_session), *held], key=lambda w: w.slot)
    base, why = new_session.build(name, cwd, windows, socket)
    if why:
        return "", f"could not recreate tmux session {name}: {why}", ""

    held = "" if slot is None else new_session.pane(f"={name}:{base + slot}", socket)
    if slot is not None and not held:
        _log.warning("could not find the lemon window of %s", name)

    return f"recreated tmux session {name}", "", held


def _restarted(row: db.Notification, held: str, cwd: str, environment: list[str]) -> bool:
    """Whether *held*'s shell started afresh in *cwd* with *environment*."""
    respawned = _tmux(row, "respawn-pane", "-k", "-t", held, "-c", cwd, *environment)
    if respawned.returncode != 0:
        _log.warning("could not start the lemon window %s: %s", held, respawned.stderr.strip())

    return respawned.returncode == 0


def start(row: db.Notification, config: Config, text: str = wake.PROMPT, held: str = "") -> str:
    """Resume *row*'s exited harness on *text* in its tmux session: in *held*, the pane
    `recreate` left for it in this resume, else in a new window. Returns why not, or ""."""
    session = str(row.metadata.get("tmux_session") or "")
    if not session:
        return "no tmux session is recorded for it"

    planned = launch.launch(row, config, text)
    if planned is None:
        return "no working directory or resume command is recorded for it"
    if why := launch.preload(planned):
        return why

    environment = window.environment_args(planned.environment)
    if held and _restarted(row, held, planned.cwd, environment):
        typed = _tmux(row, "send-keys", "-t", held, planned.line, "Enter")
        return "" if typed.returncode == 0 else f"could not type the resume into pane {held}"

    opened = _tmux(
        row,
        "new-window",
        "-d",
        "-t",
        f"={session}:",
        "-c",
        planned.cwd,
        *environment,
        "-P",
        "-F",
        "#{pane_id}",
    )
    pane = opened.stdout.strip()
    if opened.returncode != 0 or not pane:
        return f"could not open a window in tmux session {session}"

    typed = _tmux(row, "send-keys", "-t", pane, planned.line, "Enter")
    return "" if typed.returncode == 0 else f"could not type the resume into pane {pane}"


def typable(row: db.Notification) -> tuple[str, str]:
    """(*row*'s pane, "") when that pane runs *row*'s lemon, or ("", why not)."""
    if why := reach.outside(row):
        return "", why

    pane = pane_of(row)
    if not pane:
        return "", "its tmux pane could not be found"

    # A harness on a reused tty can be another lemon, which would take typing as its own.
    match owners.on_recorded_tty(row, owners.running()):
        case False:
            return "", "its recorded terminal runs another lemon now, not this one"
        case None:
            return "", "lemonaid couldn't confirm which lemon runs in its recorded terminal"

    return pane, ""


def submit_key(row: db.Notification, config: Config, text: str) -> str:
    """The key that submits *text* typed into *row*'s composer."""
    # Codex's slash-command popup ignores Cmd+Enter, so a command is submitted with plain Enter.
    if row.channel.startswith("codex:") and text.startswith("/"):
        return "Enter"

    return config.backends.get(row.channel.partition(":")[0], BackendConfig()).submit_key


def _typing(pane: str, text: str) -> list[str]:
    """A tmux command line that types *text* into *pane*. A composer drops a typed line feed, so
    each line break goes in as Ctrl-J, which Claude and Codex both take as a new line."""
    commands = [
        args
        for i, line in enumerate(text.replace("\r\n", "\n").split("\n"))
        for args in (
            *([["send-keys", "-t", pane, "C-j"]] if i else []),
            *([["send-keys", "-t", pane, "-l", "--", command.literal(line)]] if line else []),
        )
    ]

    return [arg for i, args in enumerate(commands) for arg in ([";"] if i else []) + args]


def prompt(row: db.Notification, config: Config, text: str = wake.PROMPT) -> str:
    """Type *text* into *row*'s idle harness and submit it. Returns why not, or ""."""
    pane, why = typable(row)
    if why:
        return why

    if not ready_for_input(_tmux(row, "capture-pane", "-p", "-e", "-t", pane).stdout):
        return (
            f"pane {pane} doesn't show an empty prompt, so typing could answer a dialog or a draft"
        )

    if _tmux(row, *_typing(pane, text)).returncode != 0:
        return f"could not type into pane {pane}"

    time.sleep(_SUBMIT_PAUSE_SECONDS)
    key = submit.key_args(submit_key(row, config, text))
    return (
        ""
        if _tmux(row, "send-keys", "-t", pane, *key).returncode == 0
        else f"could not submit in pane {pane}"
    )
