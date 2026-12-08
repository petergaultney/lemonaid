"""Optional local name suggestions for a lead's own new child briefs."""

import argparse
import json
import re
import sqlite3
import subprocess
from pathlib import Path

from ..config import BriefConfig, load_config
from ..log import get_logger
from . import frontmatter, identity, lemon, linked_asks, name_words, store

_log = get_logger("brief.child_naming")
_TITLE = re.compile(r"^# +(.+)$", re.MULTILINE)
_TIMEOUT_SECONDS = 2
_MAX_PAIRS = 256
REFUSAL = "--semantic-name is available only to configured callers creating their own children"


def add_argument(parser: argparse.ArgumentParser | argparse._ArgumentGroup) -> None:
    parser.add_argument(
        "--semantic-name",
        action="store_true",
        help="Try the configured local brief namer for your own new child",
    )


def eligible(config: BriefConfig, conn: sqlite3.Connection, parent: str) -> bool:
    """The configured caller is creating a child of its own."""
    if not config.child_name_command or not config.child_name_callers:
        return False

    if parent != "self" and parent not in config.child_name_callers:
        return False

    try:
        caller = lemon.own_id(conn)
    except (LookupError, ValueError, store.ChangedUnderneath):
        return False

    return caller in config.child_name_callers and parent in ("self", caller)


def suggestions(command: tuple[str, ...], text: str) -> name_words.Words:
    """Read the title and Goal and return whole pairs in the order the command prints."""
    body = frontmatter.split(text)[1]
    if not (title := _TITLE.search(body)):
        return name_words.NONE

    goal = linked_asks.section(body, "Goal", heading_level=2) or ""
    payload = json.dumps({"title": title[1].strip(), "goal": goal})
    try:
        result = subprocess.run(
            command, input=payload, capture_output=True, encoding="utf-8", timeout=_TIMEOUT_SECONDS
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        _log.warning("Child brief naming command could not run")
        return name_words.NONE

    if result.returncode:
        _log.warning("Child brief naming command exited with status %d", result.returncode)
        return name_words.NONE

    pairs = tuple(
        dict.fromkeys(
            pair for line in result.stdout.splitlines() if (pair := name_words.shaped(line.strip()))
        )
    )[:_MAX_PAIRS]
    return name_words.Words(pairs=pairs)


def assign(conn: sqlite3.Connection, path: Path) -> str:
    """Name a prepared brief for its allowed caller, preserving any assigned ID."""
    config = load_config().brief
    if not eligible(config, conn, "self"):
        raise ValueError(REFUSAL)

    if identity.from_path(path):
        return identity.ensure(conn, path)

    text = path.read_text()
    hints = name_words.read(text)
    if hints and hints.malformed:
        raise ValueError("malformed Name words")

    words = (
        hints
        if hints and hints != name_words.NONE
        else suggestions(config.child_name_command, text)
    )
    return identity.ensure(conn, path, words=words)
