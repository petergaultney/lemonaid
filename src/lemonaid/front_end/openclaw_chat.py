"""A chat room as a front end: the room an OpenClaw gateway serves a lemon's session in.

There is no terminal to find or type into, and nothing to show. The gateway runs
its turns (see `openclaw`); prompting one sends the text with `chat.send`, the call OpenClaw's
own chat clients make for what their user types. A command an OpenClaw session runs is "in"
this front end, and `lemon start` from it opens a new session of the same agent.
"""

import base64
import re
import typing as ty
import uuid
from collections import abc

from ..config import Config
from ..harness.openclaw import gateway, restore, sessions
from ..inbox import db, unreachable
from ..log import get_logger
from . import interface

_log = get_logger("front_end.openclaw_chat")

NAME = "openclaw-chat"
_SEND_TIMEOUT_SECONDS = 60  # the gateway answers once it has started the turn
# How the gateway starts its refusal of one file, such as an image over its size for one. It
# refuses files before it starts a turn, and keeps none of them.
_REFUSED_FILE = re.compile(r"INVALID_REQUEST: (?:\w*Error: )?attachment ")


def _refuses_a_file(error: gateway.Refused) -> bool:
    return bool(_REFUSED_FILE.match(str(error)))


def _send(
    session_key: str,
    text: str,
    attachments: abc.Sequence[dict] = (),
    sending: abc.Callable[[str], None] = lambda key: None,
    by_cli: bool = True,
) -> None:
    """*sending* hears the send's idempotency key, which the session's history records."""
    key = str(uuid.uuid4())
    sending(key)
    params = {
        "sessionKey": session_key,
        "message": text,
        "idempotencyKey": key,
        **({"attachments": list(attachments)} if attachments else {}),
    }
    gateway.call(  # files are too large for the CLI's command line
        sessions.cli(),
        "chat.send",
        params,
        _SEND_TIMEOUT_SECONDS,
        **({"by_cli": False} if attachments or not by_cli else {}),
    )


def send(session_key: str, text: str, attachments: abc.Sequence[dict] = ()) -> str:
    """Send *text* into a session as its user's, with *attachments* as `chat.send` takes them
    (`mimeType`, `fileName`, base64 `content`). Returns why not, or ""."""
    try:
        _send(session_key, text, attachments)
    except OSError as error:
        return f"chat.send failed: {error}"

    return ""


def _send_restoring(session_key: str, text: str, *how: ty.Any, **named: ty.Any) -> None:
    """`_send`, for text a person typed: an archived session is restored and sent to once more.
    A second refusal is raised, not retried."""
    try:
        _send(session_key, text, *how, **named)
    except gateway.Refused as error:
        # a refused file's name may say anything, "is archived" too
        if _refuses_a_file(error) or not restore.is_archived_refusal(error):
            raise

        _log.info("restoring archived session %s to deliver typed text", session_key)
        restore.restore(sessions.cli(), session_key)
        _send(session_key, text, *how, **named)


def send_restoring(session_key: str, text: str) -> str:
    """Send text a person typed, restoring an archived session. Returns why not, or ""."""
    try:
        _send_restoring(session_key, text)
    except OSError as error:
        return f"chat.send failed: {error}"

    return ""


def _attachments(files: abc.Sequence[interface.File]) -> list[dict]:
    return [
        {
            "type": "image" if each.mime.startswith("image/") else "file",
            "mimeType": each.mime,
            "fileName": each.name,
            "content": base64.b64encode(each.path.read_bytes()).decode(),
        }
        for each in files
    ]


def reach(row: db.Notification) -> str:
    if not sessions.session_key(row.channel):
        return f"{row.channel} is not an OpenClaw session"

    return unreachable.reason(row)


def typed(
    row: db.Notification,
    config: Config,
    text: str,
    files: abc.Sequence[interface.File],
    in_folder: str,
) -> str:
    if why := reach(row):
        return why

    key = sessions.session_key(row.channel)
    if not files:
        return send_restoring(key, text)

    def sending(send_key: str) -> None:
        for position, each in enumerate(files):
            each.sent(send_key, position)

    try:
        embedded = _attachments(files)
    except OSError as error:
        return f"can't read an attached file: {error}"

    try:
        try:
            _send_restoring(key, text, embedded, sending)
        except (gateway.TooLarge, gateway.Refused) as error:
            if isinstance(error, gateway.Refused) and not _refuses_a_file(error):
                raise

            _log.info("naming the files' folder to %s instead: %s", key, error)
            # not by the CLI, whose gateway may be on a machine without the folder
            _send_restoring(key, in_folder, by_cli=False)
            for each in files:
                each.lent()
    except OSError as error:
        return f"chat.send failed: {error}"

    return ""


def prompt(row: db.Notification, config: Config, text: str) -> str:
    return reach(row) or send(sessions.session_key(row.channel), text)


def interrupt(row: db.Notification) -> str:
    """Abort the session's running turn with `chat.abort`, as OpenClaw's chat clients' stop
    does. Returns why not, or ""."""
    key = sessions.session_key(row.channel)
    if not key:
        return f"{row.channel} is not an OpenClaw session"

    try:
        aborted = gateway.call(
            sessions.cli(), "chat.abort", {"sessionKey": key}, _SEND_TIMEOUT_SECONDS
        )
    except OSError as error:
        return f"chat.abort failed: {error}"

    return "" if aborted.get("aborted") or aborted.get("runIds") else "no turn was running"


def terminal() -> interface.Terminal:
    return interface.Terminal(
        name=NAME,
        workspace_key="",
        here=sessions.hosted,  # a command the gateway runs
        show=lambda metadata, config, on_resume=None: False,
        exists=lambda tty, instance=None, not_after=None: None,
    )
