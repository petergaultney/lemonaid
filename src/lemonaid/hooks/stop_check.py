"""Stop hook: require the unified watcher for subscribed briefs in every harness,
catch broken brief edits and its user's unanswered threads before the turn ends, and check
the lemon's final message against `[rules] patterns` (`rules/end_of_turn.py`).

A turn is sent back once for all of these, and again for unanswered threads alone, up to
`thread_holds.LIMIT` times.
"""

import json
import sys
import textwrap
import time
from pathlib import Path

from .. import brief
from ..brief.handoff import state as handoff_state
from ..inbox import db
from ..inbox.channel import UnidentifiedSession
from ..log import get_logger
from ..messages import store, waiter
from ..rules import end_of_turn
from ..watch import (
    children_waiter,
    codex_scout,
    openclaw_scout,
    push_scout,
    wait_requirements,
    wait_state,
)
from . import session_brief, thread_holds

_log = get_logger("hooks.stop_check")

ARM = {
    "claude": "Run `lemonaid watch --self --push`, which starts lemonaid's push scout and returns; "
    "only if it prints `not started`, start `lemonaid watch --self` as a background Bash task "
    "(run_in_background, timeout: 2147483647).",
    "codex": "Run `lemonaid watch --self --push` with escalated permissions, which starts "
    "lemonaid's push scout and returns; only if it prints `not started`, start "
    "`lemonaid watch --self --codex-thread` as an escalated exec_command session and rearm it "
    "after each batch.",
    "openclaw": "Run `lemonaid watch --self --push`, which starts lemonaid's push scout and returns.",
}

_BROKEN = (
    "`lemonaid brief check --self` finds {brief} broken:\n{problems}\n"
    "Fix it (the `lemonaid brief bullet` and `brief pr` verbs keep the layout), then end your turn."
)

_UNANSWERED = (
    "Your user said this in a thread in {brief}, and it has no reply yet:\n{questions}\n"
    "Write each reply with `lemonaid brief reply --self <number> -` (Markdown on stdin), then end"
    " your turn. If you can't answer yet, write what you know and what you are waiting for. If one"
    ' needs no reply, run `lemonaid brief settle --self <number> "<why>"` instead.'
)


def _missing_waiter(
    path: Path, text: str, grace: float, harness: str, session_id: str, cwd: str
) -> str:
    try:
        lemon_id = brief.identity.read(text)
    except ValueError:
        lemon_id = ""
    with db.connect() as conn:
        children = bool(children_waiter.with_briefs(conn, lemon_id)) if lemon_id else False
    required = wait_requirements.needs_unified(text, children)
    if brief.status.split(text).status == "done" and not required:
        return ""
    if lemon_id and wait_state.is_armed(lemon_id, grace):
        return ""
    if lemon_id and harness == "claude" and push_scout.ensure(session_id, lemon_id, max(grace, 3)):
        return ""
    if harness == "codex" and session_id and codex_scout.ensure_for(session_id, path):
        return ""
    if (
        harness == "openclaw"
        and lemon_id
        and openclaw_scout.ensure(session_brief.channel(harness, session_id), lemon_id, cwd)
    ):
        return ""
    if not required and harness in ("codex", "openclaw"):
        return ""
    if not required and lemon_id and waiter.is_armed(store.mailbox_for_id(lemon_id), grace):
        return ""

    why = (
        f"{push_scout.not_pushing(session_id, lemon_id)} "
        if lemon_id and harness == "claude"
        else ""
    )
    return f"{why}No unified watcher is armed for {lemon_id or path.name}. Stop separate waiters with `lemonaid watch stop --self --keep-subscriptions` first. {ARM[harness]} Then end your turn."


def _unanswered(path: Path, text: str) -> str:
    waiting = brief.threads.unanswered(text)
    if not waiting:
        return ""

    listed = "\n".join(
        textwrap.indent(f"- T{entry.number}: {entry.turns[-1].text}", "  ").removeprefix("  ")
        for entry in waiting
    )
    return _UNANSWERED.format(brief=path.name, questions=listed)


def _broken(path: Path, text: str) -> str:
    with db.connect() as conn:
        problems = brief.check.problems(conn, path, text)
    if not problems:
        return ""

    listed = "\n".join(f"- {problem}" for problem in problems)
    return _BROKEN.format(brief=path.name, problems=listed)


def _handing_off(path: Path, data: dict, harness: str) -> bool:
    try:
        channel = session_brief.channel(harness, data.get("session_id"))
    except UnidentifiedSession:
        channel = ""
    with db.connect() as conn:
        return bool(handoff_state.pending_source(conn, path, channel, time.time()))


def questions_owed(data: dict, harness: str) -> str:
    """The reason to block this Stop until the user's questions are answered, or ""."""
    path = session_brief.attached(data, harness)
    if path is None or not (reason := _unanswered(path, path.read_text())):
        return ""

    return "" if _handing_off(path, data, harness) else reason


def reason_to_block(data: dict, grace: float, harness: str = "claude") -> str:
    """The reason to block this Stop, or "" to let it through."""
    path = session_brief.attached(data, harness)
    if path is None:
        return ""

    text = path.read_text()
    handing_off = _handing_off(path, data, harness)
    return "\n\n".join(
        reason
        for reason in (
            (
                ""
                if handing_off
                else _missing_waiter(
                    path,
                    text,
                    grace,
                    harness,
                    data.get("session_id") or "",
                    data.get("cwd") or "",
                )
            ),
            "" if handing_off else _unanswered(path, text),
            _broken(path, text),
        )
        if reason
    )


def _block(session_id: str, reason: str, owed: str) -> None:
    if owed:
        thread_holds.add(session_id)
    _log.info("blocked a stop for %s: %s", session_id, reason)
    print(json.dumps({"decision": "block", "reason": reason}))


def handle(stdin_data: str | None = None, grace: float = 3.0, harness: str = "claude") -> None:
    try:
        data = json.loads(stdin_data if stdin_data is not None else sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        data = {}

    session_id = str(data.get("session_id") or "")
    owed = questions_owed(data, harness)
    if not data.get("stop_hook_active"):
        thread_holds.clear(session_id)
    elif owed and thread_holds.count(session_id) < thread_holds.LIMIT:
        _block(session_id, owed, owed)
        return

    reason = "\n\n".join(
        reason
        for reason in (
            end_of_turn.reason_to_block(data, harness),
            reason_to_block(data, grace, harness),
        )
        if reason
    )
    if not reason:
        return

    if data.get("stop_hook_active"):
        _log.warning("letting %s stop after a block: %s", session_id, reason)
        return

    _block(session_id, reason, owed)
