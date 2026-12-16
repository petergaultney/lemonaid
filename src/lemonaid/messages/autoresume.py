"""What `tell` does about a recipient that won't read the message: start it, or say why not.

A `done` or archived lemon finished its work, so it is left alone unless the
sender passed `--wake` (see `tell_delivery`). So is a parked one. A parked Claude's pane
shows Claude Code's agents view, and typing there would not reach its conversation.
A parked Codex holds its messages after an Esc interrupt, and a typed prompt would
undo its user's interrupt.
"""

import sqlite3
import typing as ty
from pathlib import Path

from ..brief import name_clash, status
from ..config import Config
from ..inbox import db, no_turn
from . import recipient, revive, wake

START = "start"  # its harness exited: resume it in a new window
PROMPT = "prompt"  # its harness is idle with no waiter: type the wake prompt into it
FINISHED = "finished"  # done or archived: leave it alone
OFF = "off"  # autoresume isn't on for its harness
ASKING = "asking"  # stopped at a question for its user: typing would answer it

CHANNEL = "lemonaid:autoresume"

_CLAUDE_RECOVERY = (
    'To bring it back and move its brief, see docs/recovery.md, under "A parked Claude lemon".'
)
_CODEX_RECOVERY = (
    "To make it read its messages, see docs/recovery.md, under "
    '"A Codex lemon whose messages Codex holds".'
)
_NO_TURN_RECOVERY = (
    "To find out why and bring it back, see docs/recovery.md, under "
    '"A lemon whose harness starts no turn for a message".'
)


class Recipient(ty.NamedTuple):
    lemon_id: str
    parent: str  # its parent's Lemon-ID, or ""
    row: db.Notification
    brief_text: str
    mailbox: Path


WAKE_HINT = (
    "To wake it so it reads this, run the same `lemonaid tell` with --wake; "
    "the message isn't sent twice."
)


def is_finished(brief_status: str, archived: bool) -> bool:
    """*archived*: its inbox row is."""
    return brief_status == "done" or archived


def plan(
    state: str, harness: str, brief_status: str, archived: bool, harnesses: frozenset[str]
) -> str:
    if is_finished(brief_status, archived):
        return FINISHED

    if state == recipient.ASKING:
        return ASKING

    if harness not in harnesses:
        return OFF

    return START if state == recipient.DEAD else PROMPT


def _ask(parent: str) -> str:
    return f"ask its parent {parent} to resume it" if parent else "ask your user to resume it"


def now_line(text: str) -> str:
    """The first line of `## Now` that isn't a sub-heading or a table."""
    lines = (line.strip() for line in status.split(text).now.splitlines())
    return next(
        (line.removeprefix("- ") for line in lines if line and not line.startswith(("#", "|"))),
        "",
    )


def finished_line(lemon_id: str, brief_text: str, marked: str, running: bool) -> str:
    """*marked* says how it finished: "archived", or "marked done"."""
    parts = status.split(brief_text)
    return " ".join(
        [
            f"{lemon_id} {'' if running else 'is not running and '}was {marked}",
            f"(Status: {parts.raw_status or 'none'}; Now: {now_line(brief_text) or 'empty'}).",
            "The message is queued.",
            WAKE_HINT,
        ]
    )


def finished(found: Recipient, state: recipient.State) -> str:
    parts = status.split(found.brief_text)
    return finished_line(
        found.lemon_id,
        found.brief_text,
        "archived" if found.row.is_archived else f"marked {parts.status or 'done'}",
        state.state != recipient.DEAD,
    )


def started(found: Recipient, action: str) -> str:
    snoozed = " It stays snoozed." if found.row.is_snoozed else ""
    if action == START:
        last = status.split(found.brief_text).status
        said = f"its last status was {last}" if last else "its brief set no status"
        return (
            f"{found.lemon_id} was not running and {said}; "
            f"lemonaid started a resume for you, and it reads the message once it is up.{snoozed}"
        )

    return (
        f"{found.lemon_id} was idle with no mailbox waiter; lemonaid prompted it to read "
        f"the message.{snoozed}"
    )


def failed(found: Recipient, state: recipient.State, why: str) -> str:
    return (
        f"queued, but {found.lemon_id} is {state.state} ({state.detail}) and lemonaid "
        f"could not start it: {why}. Don't send it again; tell your user, your parent "
        "if you have one, or both."
    )


def off(lemon_id: str, parent: str, state: recipient.State) -> str:
    return (
        f"queued, but {lemon_id} will not read it until it comes back: {state.state}, "
        f"{state.detail}. Don't send it again; {_ask(parent)}."
    )


def parked(lemon_id: str, state: recipient.State, recovery: str) -> str:
    """*recovery* says where the steps for its harness are."""
    return (
        f"queued, but {lemon_id} will not read it: {state.detail}. lemonaid won't type into "
        "its pane or start a second copy. Don't send it again; tell your user, your parent "
        f"if you have one, or both. {recovery}"
    )


def crash_looping(found: Recipient) -> str:
    """Tell the sender, and the user, that *found* won't be started again for now."""
    line = (
        f"queued, but {found.lemon_id} is crash-looping and not responding: lemonaid has "
        "started it too often recently and won't start it again yet. Don't send it again; "
        "tell your user, your parent if you have one, or both."
    )
    with db.connect() as conn:
        post(conn, f"ALERT: {found.lemon_id} is crash-looping; autoresume stopped starting it.")
    return line


def post(conn: sqlite3.Connection, line: str) -> None:
    """One line in the user's inbox, under the channel autoresume reports on."""
    db.add(conn, CHANNEL, line, name="autoresume")


def respond(found: Recipient, state: recipient.State, config: Config) -> tuple[str, bool]:
    """What to tell the sender about a recipient in *state*, and whether it will now read the message."""
    state = recipient.confirmed(found.row, state)
    if state.state == recipient.PARKED:
        return parked(
            found.lemon_id,
            state,
            _NO_TURN_RECOVERY
            if no_turn.reason(found.row)
            else _CODEX_RECOVERY
            if found.row.channel.startswith("codex:")
            else _CLAUDE_RECOVERY,
        ), False

    if state.state == recipient.GONE:
        return (
            f"queued, but {found.lemon_id}'s OpenClaw agent was removed, so it won't read it. "
            "A lemon on the gateway's machine can move its brief to a new session."
        ), False

    if state.state == recipient.MOVED:
        return (
            f"queued, but {found.lemon_id} {state.detail}, so lemonaid won't start a second "
            "copy or type into the old one. It reads the message once its mailbox waiter is armed; "
            "`lemonaid restore` points its row at its pane."
        ), False
    action = plan(
        state.state,
        found.row.channel.partition(":")[0],
        status.split(found.brief_text).status,
        found.row.is_archived,
        config.messages.autoresume,
    )
    if action == FINISHED:
        return finished(found, state), False

    if action == OFF:
        return off(found.lemon_id, found.parent, state), False

    if action == ASKING:
        return (
            f"queued, but {found.lemon_id} stopped mid-turn to ask its user something and "
            "will read it after it is answered. Don't send it again; tell your user."
        ), False

    with db.connect() as conn:
        name_clash.warn(conn, found.lemon_id)
    outcome = revive.revive(found.row, found.mailbox, action == START, config, wake.PROMPT)
    if outcome.kind == revive.STARTING:
        return (
            f"{found.lemon_id} is already being started, and reads the message once it is up.",
            True,
        )

    if outcome.kind == revive.CRASH_LOOPING:
        return crash_looping(found), False

    line = failed(found, state, outcome.why) if outcome.why else started(found, action)
    with db.connect() as conn:
        post(conn, line)
    return line, not outcome.why
