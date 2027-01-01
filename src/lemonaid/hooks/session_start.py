"""SessionStart guidance for the one watcher attached lemons arm each turn."""

import json
import os
import sys
from pathlib import Path

import lemonaid.tasks.briefs.session

from .. import brief, docs, untracked
from ..config import load_config
from ..docs import harness_docs
from ..inbox import db
from ..launch.restart import native
from ..log import get_logger
from ..watch import harness_scouts, own_edits
from . import context_docs, harness_start, session_brief, session_gate

_log = get_logger("hooks.session_start")

# A forked thread's history still holds the copy its start injected; `_docs` judges a resume's.
_DOCS_SOURCES = frozenset({"startup", "clear", "compact"})


def _lemon_id(path: Path) -> str:
    try:
        return brief.identity.read(path.read_text())
    except (OSError, ValueError):
        return ""


def _tasks(path: Path) -> str:
    with db.connect() as conn:
        held = lemonaid.tasks.briefs.session.context(conn, path, load_config().tasks.enabled)
    return f"\n\n{held}" if held else ""


def _watching(harness: str, path: Path, session: str, moved: str) -> str:
    scout, lemon_id = harness_scouts.named(harness), _lemon_id(path)
    if session and lemon_id and scout.at_start(session, lemon_id):
        return (
            moved + f"Your brief is {path}. Read it and the current state of your work first. "
            "lemonaid is watching for you: it reads your Watching section, PRs, Docs, children "
            "and mailbox, and pushes every pending change into this session together. Handle "
            "each batch as it arrives. "
            "Keep document rows watched while this session exists, including when its Status is done."
        )

    notice = scout.not_pushing(session, lemon_id) if lemon_id else ""
    return (
        moved
        + (f"{notice} " if notice else "")
        + f"Your brief is {path}. Read it and the current state of your work first. "
        f"Check `lemonaid watch --self --status`; if none is running, {scout.arm} "
        "It reads your Watching section, PRs, Docs, children and mailbox, reports every pending "
        "change together, and exits. Handle the whole batch and rearm it before ending that turn. "
        "Keep document rows watched while this session exists, including when its Status is done."
    )


def context(data: dict, harness: str) -> str:
    native.observe(data, harness)
    session = data.get("session_id")
    start = harness_start.named(harness)
    cleared = start.before(data)
    path = session_brief.attached(data, harness)
    if session:
        start.after(session)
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
    """The classic docs for a history that doesn't hold them, in a harness that loads none itself.

    A resume holds them already, unless it is the thread's first start, as in a lemon launched
    on Codex's shared daemon, or the thread last started in another mode."""
    config = load_config()
    session = data.get("session_id") or ""
    mode = docs.mode.session_mode(harness, session, os.environ.get(docs.mode.ENV, ""), config.docs)
    if not harness_docs.named(harness).given_classic:
        return ""

    source = data.get("source", "startup")
    try:
        before = docs.mode.began(harness, session, mode) if session else mode
    except OSError as e:
        _log.warning("could not record the docs mode %s started in: %s", session, e)
        before = mode  # most resumes hold the docs, and each would get them again
    lacking = source == "resume" and before != mode
    if source not in _DOCS_SOURCES and not lacking:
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
