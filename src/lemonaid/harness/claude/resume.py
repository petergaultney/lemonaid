"""Resume Claude conversations in their directory or a surviving parent."""

import os
import shlex
import sys
from pathlib import Path

from ... import docs
from ...config import load_config
from ...inbox import db
from ...inbox.channel import UnidentifiedSession, channel_id
from ...resume_directory import surviving_directory
from .projects import find_session_project


def _recorded_directory(session_id: str) -> str:
    """The directory lemonaid's inbox row records for the session, if it still exists.

    `lemon move` changes it before resuming the session somewhere else, where
    Claude's own history has not seen it yet.
    """
    try:
        channel = channel_id("claude", session_id)
    except UnidentifiedSession:
        return ""

    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None or row.metadata.get("session_id") != session_id:
        return ""

    cwd = str(row.metadata.get("cwd") or "")
    return cwd if cwd and Path(cwd).is_dir() else ""


def _resume_context(session_id: str) -> tuple[str, str]:
    if recorded := _recorded_directory(session_id):
        return recorded, session_id

    project = find_session_project(session_id)
    if not project:
        print(f"Session {session_id} not found in Claude history", file=sys.stderr)
        sys.exit(1)

    if Path(project).is_dir():
        return project, session_id

    projects = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))) / "projects"
    transcripts = list(projects.glob(f"*/{session_id}.jsonl"))
    if len(transcripts) != 1:
        print(
            f"Cannot resume {session_id}: expected one saved transcript, found {len(transcripts)}",
            file=sys.stderr,
        )
        sys.exit(1)

    directory = surviving_directory(project)
    print(f"Original directory is gone: {project}. Resuming in {directory}.", file=sys.stderr)
    return directory, str(transcripts[0])


def _docs_flags(session_id: str, project: str, claude_args: list[str]) -> list[str]:
    """The flags that give the resumed session the docs of its mode, with the environment
    its hooks read; none when *claude_args* bring their own system prompt file or settings."""
    if {"--append-system-prompt-file", "--settings"} & set(claude_args):
        return []

    given = docs.launch.resumed(
        session_id, Path(project), load_config(), shlex.join(["claude", *claude_args])
    )
    if given.warning:
        print(given.warning, file=sys.stderr)
    for name in (docs.start.START_ENV, docs.mode.ENV):  # a resume from a lemon's own shell
        os.environ.pop(name, None)
    os.environ.update(given.environment)
    return list(given.claude_flags)


def resume_session(session_id: str, prompt: str = "") -> None:
    """cd to the correct project directory and exec claude --resume, starting on *prompt* if given."""
    project, target = _resume_context(session_id)
    os.chdir(project)
    os.execvp(
        "claude",
        [
            "claude",
            *_docs_flags(session_id, project, []),
            "--resume",
            target,
            *([prompt] if prompt else []),
        ],
    )


def forward_to_claude(claude_args: list[str]) -> None:
    """Forward args to claude, resolving --resume to the correct project dir.

    If --resume is among the args, looks up the project directory and cd's
    there before exec'ing, and adds the flags that give the session the docs of its
    mode. Other args are passed through verbatim.
    """
    for i, arg in enumerate(claude_args):
        if arg == "--resume" and i + 1 < len(claude_args):
            project, target = _resume_context(claude_args[i + 1])
            claude_args = [*_docs_flags(claude_args[i + 1], project, claude_args), *claude_args]
            claude_args[claude_args.index("--resume") + 1] = target
            os.chdir(project)
            break

    os.execvp("claude", ["claude", *claude_args])


def maybe_intercept(argv: list[str]) -> bool:
    """Intercept `lemonaid claude <flags>` and forward to the real claude CLI.

    Returns True if intercepted (never actually returns — execs claude).
    Returns False if this isn't a forwarding case.

    Args:
        argv: sys.argv[1:] from the main entry point
    """
    if (
        len(argv) >= 2
        and argv[0] == "claude"
        and argv[1].startswith("-")
        and argv[1] not in ("-h", "--help")
    ):
        forward_to_claude(argv[1:])

    return False
