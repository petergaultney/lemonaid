"""Putting the terminal on a session from the inbox, and what to offer when that fails."""

import shlex
import subprocess
from collections import abc

from textual.widget import Widget

from .... import resume
from ....config import Config
from ....handlers import handle_notification
from ....log import get_logger
from ....restore import asked
from ... import db, resume_archived
from . import restore_offer
from .resume_error import ResumeErrorScreen

_log = get_logger("tui")


def copy_command(widget: Widget, command: str) -> None:
    """Put a resume command on the clipboard, or show it where there is none."""
    try:
        subprocess.run(["pbcopy"], input=command.encode(), check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        widget.notify(f"Resume: {command}", severity="information")
    else:
        widget.notify("Copied resume command to clipboard")


def copy_resume(widget: Widget, command: str) -> None:
    """Hand a resume command over: on the clipboard, else on screen."""
    try:
        subprocess.run(["pbcopy"], input=command.encode(), check=True)
        widget.notify(f"Copied: {command}")
    except (subprocess.CalledProcessError, FileNotFoundError):
        widget.notify(f"Resume: {command}", severity="information")


def resume_failed(widget: Widget, command: str, reason: str) -> None:
    _log.warning("resume failed: %s", reason)
    widget.app.push_screen(
        ResumeErrorScreen(
            "Could not resume that session",
            f"{reason} Copy the command to run it in a terminal of your choice.",
            offer="copy the resume command",
            details=command,
        ),
        lambda copy: copy_command(widget, command) if copy else None,
    )


def _no_destination(widget: Widget, notification: db.Notification, cwd: str, command: str) -> None:
    widget.app.push_screen(
        ResumeErrorScreen(
            "No safe tmux destination",
            "Lemonaid could not identify one existing session safely. "
            "Copy this command, then paste it into the session where you want "
            "the lemon to run.",
            offer="copy the resume command",
            details=(
                f"Original directory is gone: {notification.metadata.get('cwd')}. "
                f"The conversation will resume in {cwd}.\n\n{command}"
                if cwd != notification.metadata.get("cwd")
                else command
            ),
        ),
        lambda copy: copy_command(widget, command) if copy else None,
    )


def switch_to(
    widget: Widget,
    notification: db.Notification,
    config: Config,
    archive: abc.Callable[[int], None],
) -> bool:
    """Put the terminal on this session, recreating its pane if it is gone.

    On failure, offer the resume command where one can be built, else to
    `archive` the row.
    """
    if restore_offer.is_offer(notification.channel):
        restore_offer.offer(widget, notification.message)
        return True

    # Channel drives cwd-based fallback resolution; name is the
    # session name to reuse if the pane is gone and we respawn.
    if handle_notification(
        {**notification.metadata, "channel": notification.channel, "name": notification.name or ""},
        config,
        switch_source=notification.switch_source,
        on_tmux_resume=lambda tty: resume_archived.record_inbox_resume(notification, tty),
    ):
        return True

    if uri := notification.metadata.get("open_uri"):  # a document: it has no pane to bring back
        widget.notify(f"Could not open {uri}", severity="error", markup=False)
        return False

    if told := asked.ask(notification.channel, notification.metadata, notification.name or ""):
        widget.notify(told)
        return True

    found = (
        resume.build_resume_command(config, notification.channel, notification.metadata)
        if notification.switch_source == "tmux"
        else None
    )
    if found:
        cwd, argv = found
        _no_destination(widget, notification, cwd, f"cd {shlex.quote(cwd)} && {shlex.join(argv)}")
        return False

    title = "Could not switch to that session"
    message = "Its pane is gone and lemonaid could not recreate one for it."
    _log.warning("%s: %s", title, message)
    widget.app.push_screen(
        ResumeErrorScreen(
            title,
            message + " Open its brief with b, or restore its directory and try again.",
            offer="archive it",
        ),
        lambda archive_it: archive(notification.id) if archive_it else None,
    )
    return False


def resume_unavailable(widget: Widget) -> None:
    widget.app.push_screen(
        ResumeErrorScreen(
            "Resume unavailable",
            "This backend or its saved session details do not provide a resume command. "
            "Press Escape to return, then b to read its brief. Restore its directory "
            "or start the harness manually with the saved session ID.",
        )
    )
