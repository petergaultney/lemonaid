"""SessionStart guidance for the one watcher attached lemons arm each turn."""

import json
import os
import sys
import time
from pathlib import Path

import lemonaid.tasks.briefs.session

from .. import brief, docs, untracked
from ..brief.handoff import clear as handoff_clear
from ..config import load_config
from ..harness.codex import startup, thread_name
from ..inbox import db
from ..inbox.channel import channel_id
from ..launch.restart import native
from ..lemon_watchers import get_tty
from ..log import get_logger
from ..watch import codex_scout, own_edits, push_scout
from . import context_docs, session_brief, session_gate, stop_check

_log = get_logger("hooks.session_start")

# A resumed or forked thread's history still holds the copy its start injected.
_DOCS_SOURCES = frozenset({"startup", "clear", "compact"})

# `lemonaid claude session-start` registers the new session's row; Claude runs it beside this hook.
_ROW_WAIT_SECONDS = 3


def _carry_across_clear(session_id: str) -> str:
    """The channel that `/clear` ended, once its brief belongs to *session_id*; else ""."""
    tty = get_tty()
    if not tty:
        return ""

    channel = channel_id("claude", session_id)
    with db.connect() as conn:
        found = handoff_clear.cleared(conn, channel, tty, time.time())
        if found is None:
            return ""

        source, path, cleared_at = found
        deadline = time.monotonic() + _ROW_WAIT_SECONDS
        while (
            db.get_by_channel(conn, channel, unread_only=False) is None
            and time.monotonic() < deadline
        ):
            time.sleep(0.1)
        if not handoff_clear.carry(conn, source, path, channel, tty, cleared_at):
            _log.warning("kept %s on %s after /clear; %s took no brief", path, source, channel)
            return ""

    _log.info("moved %s from %s to %s after /clear", path, source, channel)
    return source


def _pushed(path: Path, session_id: str) -> bool:
    try:
        lemon_id = brief.identity.read(path.read_text())
    except (OSError, ValueError):
        return False

    # The session normally lists its socket before this hook runs; allow a moment in case it lags.
    return (
        bool(lemon_id)
        and push_scout.ensure(session_id, lemon_id, grace=3, wait=2)
        and push_scout.running(lemon_id, session_id)
    )


def _not_pushing(path: Path, session_id: str, harness: str) -> str:
    try:
        lemon_id = brief.identity.read(path.read_text())
    except (OSError, ValueError):
        return ""

    notice = (
        push_scout.not_pushing(session_id, lemon_id) if harness == "claude" and lemon_id else ""
    )
    return f"{notice} " if notice else ""


def _tasks(path: Path) -> str:
    with db.connect() as conn:
        held = lemonaid.tasks.briefs.session.context(conn, path, load_config().tasks.enabled)
    return f"\n\n{held}" if held else ""


def _watching(harness: str, path: Path, session: str, moved: str) -> str:
    if (harness == "claude" and _pushed(path, session)) or (
        harness == "codex" and session and codex_scout.ensure_for(session, path)
    ):
        return (
            moved + f"Your brief is {path}. Read it and the current state of your work first. "
            "lemonaid is watching for you: it reads your Watching section, PRs, Docs, children "
            "and mailbox, and pushes every pending change into this session together. Handle "
            "each batch as it arrives. "
            "Keep document rows watched while this session exists, including when its Status is done."
        )

    return (
        moved
        + _not_pushing(path, session, harness)
        + f"Your brief is {path}. Read it and the current state of your work first. "
        f"Check `lemonaid watch --self --status`; if none is running, {stop_check.ARM[harness]} "
        "It reads your Watching section, PRs, Docs, children and mailbox, reports every pending "
        "change together, and exits. Handle the whole batch and rearm it before ending that turn. "
        "Keep document rows watched while this session exists, including when its Status is done."
    )


def context(data: dict, harness: str) -> str:
    native.observe(data, harness)
    session = data.get("session_id")
    cleared = (
        _carry_across_clear(session)
        if harness == "claude" and session and data.get("source") == "clear"
        else ""
    )
    if harness == "codex":
        startup.register(data)  # so the brief waiting on its window can claim it now
    path = session_brief.attached(data, harness)
    if harness == "codex" and session:
        thread_name.push(session)  # once the brief and the name waiting with it are claimed
    if session:
        session_gate.mark(own_edits.root(), f"{harness}-{session}", path)
    if path is None:
        return ""

    moved = (
        f"lemonaid moved your brief and inbox name here from {cleared}, the session before /clear. "
        if cleared
        else ""
    )
    return _watching(harness, path, session or "", moved) + _tasks(path)


def _docs(data: dict, harness: str) -> str:
    """The classic docs for a Codex history that doesn't hold them; Claude loads its own.

    A resume holds them already, unless the thread last started in another mode."""
    config = load_config()
    session = data.get("session_id") or ""
    mode = docs.mode.session_mode(harness, session, os.environ.get(docs.mode.ENV, ""), config.docs)
    if harness != "codex":
        return ""

    source = data.get("source", "startup")
    try:
        before = docs.mode.began(harness, session, mode) if session else ""
    except OSError as e:
        _log.warning("could not record the docs mode %s started in: %s", session, e)
        before = ""
    changed = source == "resume" and before not in ("", mode)
    if source not in _DOCS_SOURCES and not changed:
        return ""

    root = docs.mode.classic_root(config)
    return context_docs.expand(root) if root and mode == "classic" else ""


def handle(harness: str) -> None:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return

    if not isinstance(data, dict):
        return

    text = "\n\n".join(
        part
        for part in (
            _docs(data, harness),
            "" if untracked.by_environment() else context(data, harness),
        )
        if part
    )
    if not text:
        return

    print(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
        )
    )
